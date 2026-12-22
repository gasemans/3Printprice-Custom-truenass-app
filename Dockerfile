FROM python:3.12-alpine
WORKDIR /app
COPY server.py ./server.py
COPY index.html ./index.html
COPY index.en.html ./index.en.html
ENV PORT=8080 DATA_DIR=/data
EXPOSE 8080
CMD ["python", "server.py"]

