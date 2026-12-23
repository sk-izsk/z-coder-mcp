import json
from pathlib import Path
from unittest.mock import patch

from tests.test_dependable import Temp
from tools import install_integrations


class InstallTests(Temp):
    def test_another_python_replaces_the_hooks_and_leaves_others_alone(self):
        project=self.root/'project';target=project/'.claude/settings.local.json';target.parent.mkdir(parents=True);(self.root/'config.json').write_text('{}')
        target.write_text(json.dumps({'hooks':{'Stop':[{'matcher':'*','hooks':[{'type':'command','command':'say "done'}]}]}}))
        with patch.object(install_integrations,'state_directory',return_value=self.root),patch('builtins.print'):
            for python in ('/one/python3','/two/python 3'):
                with patch.object(install_integrations.sys,'executable',python):install_integrations.install_claude(project)
        hooks=json.loads(target.read_text())['hooks'];commands={event:[h['command'] for g in groups for h in g['hooks']] for event,groups in hooks.items()}
        self.assertEqual((len(commands['PermissionRequest']),len(commands['PreToolUse']),len(commands['Stop']),commands['Stop'][0]),(1,2,2,'say "done'));self.assertNotIn('/one/',json.dumps(commands))
