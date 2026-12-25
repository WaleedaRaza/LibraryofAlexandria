-- Scholia (public notes). Apply once in the Supabase SQL editor before turning on SCHOLIA_ENABLED.
ALTER TABLE public.highlights ADD COLUMN IF NOT EXISTS visibility TEXT NOT NULL DEFAULT 'private';
ALTER TABLE public.highlights DROP CONSTRAINT IF EXISTS highlights_visibility_check;
ALTER TABLE public.highlights ADD CONSTRAINT highlights_visibility_check CHECK (visibility IN ('private', 'public'));
ALTER TABLE public.highlights ADD COLUMN IF NOT EXISTS published_at TIMESTAMPTZ;
ALTER TABLE public.highlights ADD COLUMN IF NOT EXISTS hidden_at TIMESTAMPTZ;
CREATE INDEX IF NOT EXISTS idx_highlights_public ON public.highlights (book_id, page_number) WHERE visibility = 'public';
CREATE INDEX IF NOT EXISTS idx_highlights_published ON public.highlights (published_at DESC) WHERE visibility = 'public';

CREATE TABLE IF NOT EXISTS public.scholion_keep (
    user_id TEXT NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
    highlight_id TEXT NOT NULL REFERENCES public.highlights(id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ DEFAULT now(),
    PRIMARY KEY (user_id, highlight_id)
);
CREATE INDEX IF NOT EXISTS idx_scholion_keep_highlight ON public.scholion_keep (highlight_id);

CREATE TABLE IF NOT EXISTS public.scholion_report (
    id TEXT PRIMARY KEY,
    highlight_id TEXT NOT NULL REFERENCES public.highlights(id) ON DELETE CASCADE,
    reporter_id TEXT NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
    reason TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'hidden', 'dismissed')),
    created_at TIMESTAMPTZ DEFAULT now(),
    UNIQUE (highlight_id, reporter_id)
);

ALTER TABLE public.scholion_keep ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.scholion_report ENABLE ROW LEVEL SECURITY;
