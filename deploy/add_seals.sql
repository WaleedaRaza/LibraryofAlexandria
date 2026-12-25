-- Seals (Name Ten petitions). Apply once in the Supabase SQL editor before turning on SEALS_ENABLED.
CREATE TABLE IF NOT EXISTS public.ten_reading (
    combo_hash TEXT PRIMARY KEY,
    reading_json JSONB NOT NULL,
    created_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS public.ten_petition (
    play_id TEXT PRIMARY KEY REFERENCES public.ten_play(id) ON DELETE CASCADE,
    petitioner TEXT NOT NULL,
    petition_day DATE NOT NULL,
    outcome_json JSONB,
    created_at TIMESTAMPTZ DEFAULT now(),
    UNIQUE (petitioner, petition_day)
);

ALTER TABLE public.ten_reading ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.ten_petition ENABLE ROW LEVEL SECURITY;
