.PHONY: install data train post serve test docker
install:
	pip install -r requirements-dev.txt
data:
	python scripts/build_dataset.py
train:
	python scripts/train_models.py --fast
post:
	python scripts/postprocess_models.py
serve:
	uvicorn api.app:app --reload --port 8000
test:
	python -m pytest -q
docker:
	docker build -t hea-discovery-ai . && docker run -p 8000:8000 hea-discovery-ai
