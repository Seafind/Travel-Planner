.PHONY: install install-backend install-frontend backend frontend test build clean

install: install-backend install-frontend

install-backend:
	cd backend && python3.13 -m venv .venv && .venv/bin/python -m pip install -r requirements.txt

install-frontend:
	cd frontend && npm ci

backend:
	cd backend && .venv/bin/python -m uvicorn app.api.main:app --host 127.0.0.1 --port 8001 --reload

frontend:
	cd frontend && npm run dev -- --host 127.0.0.1 --port 5173

test:
	cd backend && .venv/bin/python -B -m unittest discover -s tests -v
	cd frontend && npm run build

build:
	cd frontend && npm run build

clean:
	rm -rf frontend/dist
