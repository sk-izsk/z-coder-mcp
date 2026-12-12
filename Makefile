.PHONY: test doctor

test:
	python3 -m unittest discover -s tests -v

doctor:
	python3 -m tools.desktop_doctor
