include Makefile.inc

# Default targets build local images only. Publishing is a separate, explicit step (make push REPO=... VERSION=...).
BENCH = docker compose -f docker-compose.bench.yml --env-file bench.env

.PHONY: test bench-env build bench-up bench-provision bench-down qualify manifest push login

test:
	python -m unittest discover -s tests -t . -v

bench-env:
	sh scripts/make-bench-env.sh

build: bench-env
	$(BENCH) --profile bacnet --profile provision build

bench-up: bench-env
	$(BENCH) up -d --wait web worker

bench-provision:
	$(BENCH) --profile provision run --rm provision

bench-down:
	$(BENCH) --profile bacnet --profile provision down

qualify:
	python tools/qualify.py --url http://127.0.0.1:$${BENCH_WEB_PORT:-18080} --out qualification-out

manifest:
	python tools/manifest.py --out compatibility-manifest.json

login:
	az acr login -n nfdev

# Explicit publish. Requires REPO and VERSION; nothing else in this file pushes.
push:
	@test -n "$(REPO)" -a -n "$(VERSION)" || (echo "set REPO and VERSION" && exit 1)
	docker buildx build --platform linux/amd64 -t $(REPO)boptest/bacnet:$(VERSION) . --push
	docker buildx build --platform linux/amd64 -t $(REPO)boptest/provision:$(VERSION) -f Dockerfile.provision . --push
	docker buildx build --platform linux/amd64 -t $(REPO)boptest/worker:$(VERSION) -f project1-boptest/service/worker/Dockerfile ./project1-boptest --push
	docker buildx build --platform linux/amd64 -t $(REPO)boptest/web:$(VERSION) -f project1-boptest/service/web/Dockerfile ./project1-boptest --push
