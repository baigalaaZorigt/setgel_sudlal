-- Сэтгэл апп: Supabase SQL Editor дээр ажиллуулж болно (апп өөрөө ч автоматаар үүсгэнэ)
CREATE TABLE IF NOT EXISTS moods (id BIGSERIAL PRIMARY KEY, created_at TEXT NOT NULL, mood INTEGER, energy INTEGER, anxiety INTEGER,
        sleep_hours REAL, emotions TEXT, note TEXT, score REAL, level TEXT);

CREATE TABLE IF NOT EXISTS thoughts (id BIGSERIAL PRIMARY KEY, created_at TEXT NOT NULL, situation TEXT, thought TEXT, emotion TEXT,
        intensity INTEGER, balanced TEXT);

CREATE TABLE IF NOT EXISTS test_results (id BIGSERIAL PRIMARY KEY, created_at TEXT NOT NULL, test_id TEXT, score INTEGER, max_score INTEGER,
        severity TEXT, answers TEXT);

CREATE TABLE IF NOT EXISTS sleep_logs (id BIGSERIAL PRIMARY KEY, created_at TEXT NOT NULL, night TEXT, bedtime TEXT, waketime TEXT,
        latency INTEGER, awakenings INTEGER, quality INTEGER, hours REAL, efficiency REAL, notes TEXT);

CREATE TABLE IF NOT EXISTS events (id BIGSERIAL PRIMARY KEY, created_at TEXT NOT NULL, kind TEXT, ref TEXT, xp INTEGER);

CREATE TABLE IF NOT EXISTS ai_reports (id BIGSERIAL PRIMARY KEY, created_at TEXT NOT NULL, kind TEXT, content TEXT);

CREATE TABLE IF NOT EXISTS tips (id BIGSERIAL PRIMARY KEY, section TEXT NOT NULL, audience TEXT DEFAULT '', title TEXT, body TEXT,
        sort INTEGER DEFAULT 0);

CREATE TABLE IF NOT EXISTS exercises (slug TEXT PRIMARY KEY, icon TEXT, title TEXT, category TEXT, minutes INTEGER, summary TEXT,
        steps TEXT, breath TEXT, tool TEXT, sort INTEGER DEFAULT 0, active INTEGER DEFAULT 1);

CREATE TABLE IF NOT EXISTS tests (slug TEXT PRIMARY KEY, icon TEXT, name TEXT, category TEXT, audience TEXT, minutes INTEGER,
        intro TEXT, options TEXT, questions TEXT, reverse_items TEXT, bands TEXT,
        multiplier INTEGER DEFAULT 1, crisis_item INTEGER, sort INTEGER DEFAULT 0,
        active INTEGER DEFAULT 1);

CREATE TABLE IF NOT EXISTS levels (key TEXT PRIMARY KEY, name TEXT, emoji TEXT, color TEXT, description TEXT, exercises TEXT,
        sort INTEGER DEFAULT 0);

CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);

ALTER TABLE moods ENABLE ROW LEVEL SECURITY;

ALTER TABLE thoughts ENABLE ROW LEVEL SECURITY;

ALTER TABLE test_results ENABLE ROW LEVEL SECURITY;

ALTER TABLE sleep_logs ENABLE ROW LEVEL SECURITY;

ALTER TABLE events ENABLE ROW LEVEL SECURITY;

ALTER TABLE ai_reports ENABLE ROW LEVEL SECURITY;

ALTER TABLE tips ENABLE ROW LEVEL SECURITY;

ALTER TABLE exercises ENABLE ROW LEVEL SECURITY;

ALTER TABLE tests ENABLE ROW LEVEL SECURITY;

ALTER TABLE levels ENABLE ROW LEVEL SECURITY;

ALTER TABLE settings ENABLE ROW LEVEL SECURITY;

