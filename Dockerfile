# BACnet bridge. Python 3.11: bacpypes 0.18 needs asyncore, which Python 3.12 removed.
FROM python:3.11-slim-bookworm

WORKDIR /app
COPY requirements.txt /app/
RUN pip install --no-cache-dir -r requirements.txt
COPY boptest_bridge /app/boptest_bridge
COPY app.py /app/
COPY project1-boptest/testcases /app/testcases

ENV TESTCASES_DIR=/app/testcases
CMD ["python", "-u", "app.py"]
