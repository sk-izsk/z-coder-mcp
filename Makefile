.PHONY: test doctor serve install pair hooks

test:
	python3 -m unittest discover -s tests -v

doctor:
	python3 -m tools.desktop_doctor

install:
	python3 -m companion.desktop_agent install

pair:
	python3 -m companion.desktop_agent pair

hooks:
	python3 -m tools.install_integrations --claude-project "$(project)"

serve:
	python3 -m companion.server
