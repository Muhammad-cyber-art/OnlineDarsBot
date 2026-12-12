FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 MALLOC_ARENA_MAX=2
WORKDIR /app
RUN pip install --no-cache-dir 'aiogram>=3.22,<4' 'httpx>=0.28,<0.29' 'redis>=5,<7' 'python-dotenv>=1.1,<2' && useradd --uid 10001 --create-home app
COPY main.py selection_ui.py invitations.py browser_login_ui.py ./
USER app
CMD ["python", "main.py"]
