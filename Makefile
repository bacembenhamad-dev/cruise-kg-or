# All Python runs inside Docker (host .venv Python is blocked by Windows App Control).
DC  = docker compose -f docker/docker-compose.yml --env-file .env
RUN = $(DC) run --rm
DEV = $(RUN) --no-deps dev
EXP ?=
# Host Edge prints the poster (decision D1); its own profile keeps it off an open Edge session.
EDGE ?= C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe
POSTER_DIR = $(CURDIR)/outputs/poster
EMPTY :=
SPACE := $(EMPTY) $(EMPTY)
POSTER_URL = file:///$(subst $(SPACE),%20,$(POSTER_DIR))/poster.html

.PHONY: build up down app lock lint format test test-int check-clean seed weather map route schedule pareto simplex dag recover compare experiments poster poster-pdf seed-aura shell

build:      ## build the dev image
	$(DC) build dev

up:         ## start Neo4j and wait until it is healthy
	$(DC) up -d --wait neo4j

down:       ## stop all services incl. the dashboard (data volume kept)
	$(DC) --profile app down

app:        ## dashboard on http://localhost:8501 (after make up and make seed)
	$(DC) --profile app up -d --build --wait app
	@echo "Dashboard: http://localhost:8501"

lock:       ## refresh uv.lock inside the container
	$(DEV) uv lock

lint:       ## ruff check + format check
	$(DEV) sh -c "uv run ruff check src tests && uv run ruff format --check src tests"

format:     ## ruff format + autofix
	$(DEV) sh -c "uv run ruff format src tests && uv run ruff check --fix src tests"

test:       ## unit tests (no Neo4j needed)
	$(DEV) uv run pytest -m unit

test-int:   ## integration tests against Neo4j (starts it if needed)
	$(RUN) dev uv run pytest -m integration

check-clean: ## unit tests on a clean copy of HEAD (catches files git does not track)
	git archive --format=tar HEAD | MSYS_NO_PATHCONV=1 docker run --rm -i -e PYTHONPATH=/w/src \
		-w /w cruise-kg-or-dev sh -c "tar -x && uv run pytest -q -m unit"

seed:       ## load seed/ into Neo4j
	$(RUN) dev uv run python -m cruise.kg.seed

weather:    ## fetch and freeze one weather scenario (network): make weather SCENARIO=jul_2025
	$(DEV) uv run python -m cruise.weather.fetch $(SCENARIO)

map:        ## Hs map html: make map SCENARIO=mistral_2025_03 HOUR=6
	$(DEV) uv run python -m cruise.viz.maps $(SCENARIO) $(HOUR)

route:      ## M1 routes: make route SCENARIO=mistral_2025_03 ARGS="--map-hour 9"
	$(RUN) dev uv run python -m cruise.models.m1 $(SCENARIO) $(ARGS)

schedule:   ## M2 schedule: make schedule SCENARIO=calm ARGS="--egcs open_loop"
	$(RUN) dev uv run python -m cruise.models.m2 $(SCENARIO) $(ARGS)

pareto:       ## Pareto fronts: make pareto SCENARIO=calm ARGS="--comfort --save"
	$(RUN) dev uv run python -m cruise.models.pareto $(SCENARIO) $(ARGS)

simplex:      ## hand simplex vs HiGHS: make simplex SCENARIO=calm
	$(RUN) dev uv run python -m cruise.models.simplex_check $(SCENARIO) $(ARGS)

dag:          ## M2-DAG vs PL and E2 bracketing: make dag SCENARIO=calm
	$(RUN) dev uv run python -m cruise.models.dag_check $(SCENARIO) $(ARGS)

recover:      ## M3 schedule recovery: make recover SCENARIO=calm ARGS="--closed BCN"
	$(RUN) dev uv run python -m cruise.models.recover $(SCENARIO) $(ARGS)

compare:      ## compare two saved runs: make compare ARGS="<run_a> <run_b>" (or ARGS=--list)
	$(RUN) dev uv run python -m cruise.models.compare $(ARGS)

# make experiments [EXP="E1 E3"] — E0–E6 tables and figures in outputs/experiments/
experiments:  ## validation experiments E0–E6 (after make up and make seed)
	$(RUN) dev uv run python -m cruise.experiments $(EXP)

poster:       ## A0 poster HTML in outputs/poster/ (after make experiments; no Neo4j needed)
	$(DEV) uv run python -m cruise.poster

poster-pdf:   ## print outputs/poster/poster.html to a one-page poster.pdf with host Edge (after make poster; Git Bash)
	@test -f "$(POSTER_DIR)/poster.html" || { echo "outputs/poster/poster.html absent : lancez make poster"; exit 1; }
	rm -f "$(POSTER_DIR)/poster.pdf"
	MSYS_NO_PATHCONV=1 "$(EDGE)" --headless=new --disable-gpu --no-first-run --no-pdf-header-footer \
		--user-data-dir="$(POSTER_DIR)/.edge-profile" --virtual-time-budget=20000 \
		--print-to-pdf="$(POSTER_DIR)/poster.pdf" "$(POSTER_URL)"
	@# msedge.exe returns before the PDF is written: wait for the file, then for its size to settle.
	@pdf="$(POSTER_DIR)/poster.pdf"; i=0; \
	while [ ! -s "$$pdf" ] && [ $$i -lt 120 ]; do sleep 1; i=$$((i+1)); done; \
	test -s "$$pdf" || { echo "Edge n'a pas écrit outputs/poster/poster.pdf en 120 s"; exit 1; }; \
	prev=-1; size=$$(wc -c < "$$pdf"); \
	while [ "$$size" != "$$prev" ]; do prev=$$size; sleep 1; size=$$(wc -c < "$$pdf"); done; \
	counts=$$(grep -a -o -E "/Count [0-9]+" "$$pdf" | sort -u | tr '\n' ' '); \
	[ "$$counts" = "/Count 1 " ] || { echo "le PDF n'a pas exactement une page ($$counts) : raccourcir l'affiche"; exit 1; }; \
	echo "PDF : outputs/poster/poster.pdf ($$size octets, $$i s, 1 page)"

# The credentials file Aura gives at creation, saved as aura.env (git-ignored).
AURA_ENV ?= aura.env
AURA = $(DC) run --rm --no-deps --env-from-file $(AURA_ENV) dev uv run python -m

seed-aura:    ## load the graph and the saved runs of the online dashboard into Neo4j Aura (aura.env)
	$(AURA) cruise.kg.seed
	$(AURA) cruise.models.pareto calm --comfort --save
	$(AURA) cruise.models.pareto mistral_2025_03 --comfort --save

shell:      ## bash inside the dev container
	$(RUN) dev bash
