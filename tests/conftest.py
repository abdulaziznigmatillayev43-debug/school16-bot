import os
import tempfile

_tmp = tempfile.mkdtemp()
os.environ["BOT_TOKEN"] = "123456:TESTTOKEN"
os.environ["ADMIN_IDS"] = "5"
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{_tmp}/test.db"
os.environ["REDIS_URL"] = ""
os.environ["USE_WEBHOOK"] = "false"
os.environ["THROTTLE_LIMIT"] = "100000"
os.environ["GEMINI_API_KEY"] = ""
os.environ["ANTHROPIC_API_KEY"] = ""
os.environ["OPENAI_API_KEY"] = ""
