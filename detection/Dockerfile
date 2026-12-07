FROM python:3.12-slim

WORKDIR /app
RUN pip install --no-cache-dir "scapy>=2.6,<3" "psycopg[binary]>=3.2,<4"
RUN pip install --no-cache-dir "scikit-learn==1.5.2" "joblib==1.4.2"

COPY src ./src
CMD ["python", "-u", "src/replay.py"]