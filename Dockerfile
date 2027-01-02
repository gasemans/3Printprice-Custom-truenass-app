FROM python:3.12-alpine
WORKDIR /app
COPY server.py ./server.py
COPY index.html ./index.html
COPY index.en.html ./index.en.html
COPY printprijs-192.png ./printprijs-192.png
ENV PORT=8080 DATA_DIR=/data
LABEL org.opencontainers.image.source="https://github.com/gasemans/3Printprice-Custom-truenass-app"
LABEL org.opencontainers.image.title="3Printprijs Custom TrueNAS App"
EXPOSE 8080
CMD ["python", "server.py"]
