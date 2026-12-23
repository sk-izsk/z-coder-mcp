.PHONY: test doctor serve install pair hooks push approve android-key apk ipa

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

approve:
	python3 -m companion.launch approve "$(project)"

push:
	python3 -m companion.push "$(services)" "$(key)"

android-key:
	sh scripts/android-key.sh

apk:
	sh scripts/build-apk.sh

ipa:
	sh scripts/build-ipa.sh

serve:
	python3 -m companion.server
