"""Persistent per-installation quota counters with no observable storage."""


class ReputationQuota:
    def __init__(self, store, *, per_minute=4, per_day=500):
        if (type(per_minute) is not int or type(per_day) is not int
                or not 1 <= per_minute <= 60 or not per_minute <= per_day <= 5000):
            raise ValueError("invalid_quota_limits")
        self.store = store
        self.per_minute = per_minute
        self.per_day = per_day
        self.store.db.executescript("""
            CREATE TABLE IF NOT EXISTS reputation_requests (attempted_at REAL NOT NULL);
            CREATE INDEX IF NOT EXISTS reputation_requests_timestamp
                ON reputation_requests(attempted_at);
            CREATE TABLE IF NOT EXISTS reputation_quota (
                singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
                retry_at REAL NOT NULL
            );
            INSERT OR IGNORE INTO reputation_quota VALUES (1, 0);
        """)

    def reserve(self, now):
        with self.store.transaction():
            db = self.store.db
            db.execute("DELETE FROM reputation_requests WHERE attempted_at <= ?", (now - 86400,))
            if db.execute("SELECT retry_at FROM reputation_quota").fetchone()[0] > now:
                return "provider_quota"
            if db.execute("SELECT COUNT(*) FROM reputation_requests").fetchone()[0] >= self.per_day:
                return "local_daily_quota"
            minute = db.execute(
                "SELECT COUNT(*) FROM reputation_requests WHERE attempted_at > ?", (now - 60,),
            ).fetchone()[0]
            if minute >= self.per_minute:
                return "local_rate_limit"
            db.execute("INSERT INTO reputation_requests VALUES (?)", (now,))
        return None

    def defer(self, until):
        with self.store.transaction():
            self.store.db.execute("UPDATE reputation_quota SET retry_at = max(retry_at, ?)", (until,))
