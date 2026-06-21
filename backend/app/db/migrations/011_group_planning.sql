-- Epic R16: Group / Collaborative Planning

-- Collaborators on a shared plan
CREATE TABLE IF NOT EXISTS plan_collaborators (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    request_id UUID NOT NULL REFERENCES trip_requests(id) ON DELETE CASCADE,
    user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    display_name TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'viewer'
        CHECK (role IN ('owner', 'editor', 'viewer')),
    invite_token TEXT UNIQUE,           -- null once accepted
    invite_expires_at TIMESTAMPTZ,
    joined_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_plan_collaborators_request_id ON plan_collaborators(request_id);
CREATE INDEX IF NOT EXISTS idx_plan_collaborators_user_id ON plan_collaborators(user_id);
CREATE INDEX IF NOT EXISTS idx_plan_collaborators_invite_token ON plan_collaborators(invite_token)
    WHERE invite_token IS NOT NULL;

-- Proposed constraint changes (requires owner approval)
CREATE TABLE IF NOT EXISTS constraint_proposals (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    request_id UUID NOT NULL REFERENCES trip_requests(id) ON DELETE CASCADE,
    proposed_by UUID REFERENCES users(id) ON DELETE SET NULL,
    proposed_by_name TEXT NOT NULL,
    field TEXT NOT NULL,                -- cities | budget_amount | duration_days | preferences | avoidances
    old_value JSONB,
    new_value JSONB NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'accepted', 'rejected')),
    reviewed_by UUID REFERENCES users(id) ON DELETE SET NULL,
    reviewed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_constraint_proposals_request_id ON constraint_proposals(request_id);
CREATE INDEX IF NOT EXISTS idx_constraint_proposals_status ON constraint_proposals(status)
    WHERE status = 'pending';

-- Add group fields to trip_requests
ALTER TABLE trip_requests
    ADD COLUMN IF NOT EXISTS group_size INT DEFAULT 1,
    ADD COLUMN IF NOT EXISTS is_group_plan BOOLEAN DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS cost_split_per_person NUMERIC(10,2);
