-- Apply once in the Supabase SQL editor before turning on LIBRARIAN_ENABLED or OWN_KEY_ENABLED.
-- The librarian: a private reader card, the conversation, and one row per model use.
CREATE TABLE IF NOT EXISTS public.reader_card (
    user_id TEXT PRIMARY KEY REFERENCES public.users(id) ON DELETE CASCADE,
    answers_json JSONB NOT NULL DEFAULT '[]',
    question TEXT NOT NULL DEFAULT '',
    card_json JSONB
);

CREATE TABLE IF NOT EXISTS public.librarian_message (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content TEXT NOT NULL,
    extras_json JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_librarian_message ON public.librarian_message (user_id, created_at DESC);

CREATE TABLE IF NOT EXISTS public.librarian_use (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('interview', 'ask', 'review')),
    own_key BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_librarian_use ON public.librarian_use (user_id, kind, created_at DESC);

-- A reader's own model key. Only Cloud KMS ciphertext is stored, never the key.
CREATE TABLE IF NOT EXISTS public.user_llm_credential (
    user_id TEXT PRIMARY KEY REFERENCES public.users(id) ON DELETE CASCADE,
    provider TEXT NOT NULL,
    ciphertext TEXT NOT NULL,
    last_four TEXT NOT NULL,
    created_at TIMESTAMPTZ DEFAULT now()
);
ALTER TABLE public.reader_card ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.librarian_message ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.librarian_use ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.user_llm_credential ENABLE ROW LEVEL SECURITY;
