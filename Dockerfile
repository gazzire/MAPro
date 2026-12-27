FROM python:3.12-slim
ENV MAPRO_NAVEGADOR_OCULTO=1 PYTHONUNBUFFERED=1
WORKDIR /app
# o driver do Playwright precisa da libatomic, que a imagem enxuta nao traz
RUN apt-get update && apt-get install -y --no-install-recommends libatomic1
RUN pip install --no-cache-dir playwright \
 && playwright install --with-deps chromium \
 && rm -rf /root/.cache/pip
COPY gleads.py mapro_regras.py mapro_fontes.py mapro_crm.py servidor_coletor.py ./
CMD ["python", "servidor_coletor.py"]
