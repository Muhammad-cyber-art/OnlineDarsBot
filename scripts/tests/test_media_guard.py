"""Demo flags must never activate on a public origin or production process."""
import os
from pathlib import Path
import subprocess
import sys
import unittest

ROOT=Path(__file__).resolve().parents[2]

class DemoGuardTests(unittest.TestCase):
    def run_settings(self,**overrides):
        env={**os.environ,'DJANGO_SECRET_KEY':'guard-test-only','PYTHON_DOTENV_DISABLED':'1',
             'LOCAL_DEV':'1','LOCAL_DEMO_ENABLED':'1','TUNNEL_ENABLED':'0','SQLITE_TEST':'1',
             'APP_URL':'http://127.0.0.1:5174',**overrides}
        return subprocess.run([sys.executable,'-c',
            "from config import settings; print('DEMO='+str(settings.LOCAL_DEMO_ENABLED))"],
            cwd=ROOT/'backend',env=env,capture_output=True,text=True,timeout=15)
    def test_loopback_process_can_enable_demo(self):
        result=self.run_settings()
        self.assertEqual(result.returncode,0)
        self.assertIn('DEMO=True',result.stdout)
    def test_public_origin_or_tunnel_cannot_enable_demo(self):
        for flags in ({'APP_URL':'https://lessons.school.test'},{'TUNNEL_ENABLED':'1'}):
            with self.subTest(flags=flags):
                result=self.run_settings(**flags)
                self.assertNotEqual(result.returncode,0)
                self.assertIn('Demo authentication requires',result.stderr)
    def test_production_ignores_demo_flag(self):
        result=self.run_settings(LOCAL_DEV='0',APP_URL='https://lessons.school.test')
        self.assertEqual(result.returncode,0)
        self.assertIn('DEMO=False',result.stdout)
