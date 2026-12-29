import os
import tempfile

# The API tests import api.state, which opens a database: give them a throwaway one,
# never data/railfix.db.
os.environ.setdefault("RAILFIX_DB", os.path.join(tempfile.mkdtemp(prefix="railfix-test-"), "railfix.db"))
