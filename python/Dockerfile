#
# Authors: Nuno Antunes <nmsa@dei.uc.pt>, João Antunes <jcfa@dei.uc.pt>
#

from python:3.12-alpine3.18

RUN apk update && apk add postgresql-dev gcc python3-dev musl-dev

run pip install flask==3.0.0

run pip install psycopg2-binary

# Two-factor authentication: TOTP codes and the QR code for the authenticator app
run pip install pyotp==2.12.5 segno==1.6.6

copy . /app

volume ["/app"]

workdir /app

run mkdir -p logs

EXPOSE 5000

CMD ["python", "app.py"]
