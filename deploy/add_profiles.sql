-- Apply once in the Supabase SQL editor, after add_scholia.sql, before turning on PROFILES_ENABLED.
-- Public profiles: a line about the reader, pinned published notes, recommendations.
CREATE TABLE IF NOT EXISTS public.reader_profile (
    user_id TEXT PRIMARY KEY REFERENCES public.users(id) ON DELETE CASCADE,
    reading_for TEXT NOT NULL DEFAULT '',
    hidden BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS public.profile_pin (
    user_id TEXT NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
    highlight_id TEXT NOT NULL REFERENCES public.highlights(id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ DEFAULT now(),
    PRIMARY KEY (user_id, highlight_id)
);

CREATE TABLE IF NOT EXISTS public.recommendation (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
    after_title TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL,
    author TEXT NOT NULL DEFAULT '',
    book_id TEXT,
    reason TEXT NOT NULL,
    created_at TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_recommendation_user ON public.recommendation (user_id, created_at DESC);
ALTER TABLE public.reader_profile ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.profile_pin ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.recommendation ENABLE ROW LEVEL SECURITY;
