.PHONY: test doctor prototype

test:
	python3 -m unittest discover -s tests -v

doctor:
	python3 -m tools.desktop_doctor

prototype:
	python3 -m prototype.server
