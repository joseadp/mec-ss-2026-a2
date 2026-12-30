# Book search (Part 1.3)
from datetime import date
from decimal import Decimal, InvalidOperation
from utils.database import get_db

CATEGORIES = {'1': 'Programming', '2': 'Databases', '3': 'HTML & Web design'}
TEXT_COLUMNS = ['title', 'authors', 'description', 'keywords', 'notes']
SEARCH_FIELDS = {
    'any': TEXT_COLUMNS,
    'title': ['title'],
    'authors': ['authors'],
    'desc': ['description'],
    'keys': ['keywords'],
    'notes': ['notes'],
}
MATCH_MODES = {'any', 'all', 'phrase'}
DATE_RANGES = {'-1', '7', '14', '30', '60', '90', '180', '365', '730'}
PAGE_SIZES = {'5', '10', '25', '50', '100'}
ORDER_BY = {'0': 'recomendation DESC', '1': 'book_date DESC'}
MAX_PRICE = Decimal('999999.99')


class SearchError(ValueError):
    """Invalid search input"""


def _text(args, name, max_len):
    """Optional text with max length"""
    value = args.get(name, '').strip()
    if len(value) > max_len:
        raise SearchError(f"{name} is too long.")
    if '\x00' in value:
        raise SearchError(f"{name} contains an invalid character.")
    return value or None


def _choice(args, name, allowed, default):
    """Value must be in the allowed list"""
    value = args.get(name, default)
    if value not in allowed:
        raise SearchError(f"Invalid {name}.")
    return value


def _price(args, name):
    """Optional price, 0 to MAX_PRICE"""
    value = args.get(name, '').strip()
    if not value:
        return None
    try:
        price = Decimal(value)
    except InvalidOperation:
        raise SearchError("Price must be a number.")
    if not price.is_finite() or price < 0 or price > MAX_PRICE:
        raise SearchError("Price out of range.")
    return price


def _date(args, prefix):
    """Optional date from year/month/day fields"""
    parts = [args.get(f"{prefix}_{p}", '').strip() for p in ('year', 'month', 'day')]
    if all(p in ('', '0') for p in parts):
        return None
    try:
        return date(*(int(p) for p in parts))
    except (ValueError, OverflowError):
        raise SearchError("Invalid date.")


def parse_filters(args):
    """Validate the secure form (c_* fields). Raises SearchError."""
    f = {
        'title': _text(args, 'c_name', 128),
        'author': _text(args, 'c_author', 256),
        'text': _text(args, 'c_search_input', 256),
        'text_columns': SEARCH_FIELDS[_choice(args, 'c_search_field', SEARCH_FIELDS, 'any')],
        'match': _choice(args, 'c_radio_match', MATCH_MODES, 'any'),
        'price_min': _price(args, 'c_pricemin'),
        'price_max': _price(args, 'c_pricemax'),
        'order_by': ORDER_BY[_choice(args, 'c_sp_s', ORDER_BY, '0')],
        'limit': int(_choice(args, 'c_sp_c', PAGE_SIZES, '10')),
        'summaries': _choice(args, 'c_sp_m', {'0', '1'}, '1') == '1',
        'days': None,
        'date_from': None,
        'date_to': None,
    }

    category = args.get('c_category_id', '')
    if category:
        if category not in CATEGORIES:
            raise SearchError("Invalid category.")
        f['category'] = CATEGORIES[category]
    else:
        f['category'] = None

    if f['price_min'] is not None and f['price_max'] is not None and f['price_min'] > f['price_max']:
        raise SearchError("Minimum price is higher than maximum price.")

    if _choice(args, 'c_sp_d', {'custom', 'specific'}, 'custom') == 'custom':
        days = _choice(args, 'c_sp_date_range', DATE_RANGES, '-1')
        f['days'] = None if days == '-1' else int(days)
    else:
        f['date_from'] = _date(args, 'c_sp_start')
        f['date_to'] = _date(args, 'c_sp_end')
        if f['date_from'] and f['date_to'] and f['date_from'] > f['date_to']:
            raise SearchError("Start date is after end date.")

    return f


def _like(value):
    """ILIKE pattern, with % and _ escaped"""
    value = value.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
    return '%' + value + '%'


def build_query(f):
    """SQL and params from validated filters"""
    where, params = [], []

    # Simple filters
    if f['title']:
        where.append("title ILIKE %s")
        params.append(_like(f['title']))
    if f['author']:
        where.append("authors ILIKE %s")
        params.append(_like(f['author']))
    if f['category']:
        where.append("category = %s")
        params.append(f['category'])
    if f['price_min'] is not None:
        where.append("price >= %s")
        params.append(f['price_min'])
    if f['price_max'] is not None:
        where.append("price <= %s")
        params.append(f['price_max'])

    # Text search (columns come from SEARCH_FIELDS only)
    if f['text']:
        words = [f['text']] if f['match'] == 'phrase' else f['text'].split()
        word_clauses = []
        for word in words:
            word_clauses.append("(" + " OR ".join(f"{col} ILIKE %s" for col in f['text_columns']) + ")")
            params.extend([_like(word)] * len(f['text_columns']))
        joiner = " AND " if f['match'] == 'all' else " OR "
        where.append("(" + joiner.join(word_clauses) + ")")

    # Dates
    if f['days'] is not None:
        where.append("book_date >= CURRENT_DATE - %s")
        params.append(f['days'])
    if f['date_from']:
        where.append("book_date >= %s")
        params.append(f['date_from'])
    if f['date_to']:
        where.append("book_date <= %s")
        params.append(f['date_to'])

    sql = "SELECT title, authors, category, price, book_date, description FROM books"
    if where:
        sql += " WHERE " + " AND ".join(where)

    # Order and limit (order_by comes from ORDER_BY only)
    sql += f" ORDER BY {f['order_by']} LIMIT %s"
    params.append(f['limit'])
    return sql, params


def run_query(sql, params=None):
    """Run a search, return books as dicts"""
    conn = get_db()
    try:
        cur = conn.cursor()
        cur.execute(sql, params)
        columns = [c[0] for c in cur.description]
        return [dict(zip(columns, row)) for row in cur.fetchall()]
    finally:
        conn.close()


def build_query_vulnerable(args):
    """VULNERABLE: SQL built by string concatenation, no validation"""
    where = []

    # VULN: SQL injection in every field below
    if args.get('v_name'):
        where.append("title ILIKE '%" + args['v_name'] + "%'")
    if args.get('v_author'):
        where.append("authors ILIKE '%" + args['v_author'] + "%'")
    if args.get('v_category_id'):
        category = CATEGORIES.get(args['v_category_id'], args['v_category_id'])
        where.append("category = '" + category + "'")
    if args.get('v_pricemin'):
        where.append("price >= " + args['v_pricemin'])
    if args.get('v_pricemax'):
        where.append("price <= " + args['v_pricemax'])

    text = args.get('v_search_input', '')
    if text:
        field = args.get('v_search_field', 'any')
        columns = SEARCH_FIELDS.get(field, [field])
        match = args.get('v_radio_match', 'any')
        words = [text] if match == 'phrase' else text.split()
        word_clauses = ["(" + " OR ".join(col + " ILIKE '%" + w + "%'" for col in columns) + ")" for w in words]
        where.append("(" + (" AND " if match == 'all' else " OR ").join(word_clauses) + ")")

    if args.get('v_sp_d', 'custom') == 'custom':
        days = args.get('v_sp_date_range', '-1')
        if days != '-1':
            where.append("book_date >= CURRENT_DATE - " + days)
    else:
        for prefix, op in (('v_sp_start', '>='), ('v_sp_end', '<=')):
            year = args.get(prefix + '_year', '')
            if year:
                day = year + "-" + args.get(prefix + '_month', '1') + "-" + args.get(prefix + '_day', '1')
                where.append("book_date " + op + " '" + day + "'")

    sql = "SELECT title, authors, category, price, book_date, description FROM books"
    if where:
        sql += " WHERE " + " AND ".join(where)

    # VULN: ORDER BY and LIMIT taken from input
    order_by = ORDER_BY.get(args.get('v_sp_s', '0'), args.get('v_sp_s'))
    sql += " ORDER BY " + order_by + " LIMIT " + args.get('v_sp_c', '10')
    return sql
