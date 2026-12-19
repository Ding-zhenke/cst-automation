"""Judge corrections by observed failures, without relying on a retry count."""
from .store import digest, identifier


def draft_id(task_id, index):
    """Preserve the original IDs. A long task can outgrow the 100-character limit."""
    suffix = f'-retry{index}' if index else ''
    name = task_id + suffix
    if len(name) > 100:
        name = f'rebuild-{digest(task_id)}{suffix}'
    return identifier(name)


def _normalized(text):
    return ' '.join(text.casefold().split())


def record_failure(state):
    """Record evidence and drop unused automatic fallbacks before the next save."""
    attempts = state['attempts']
    current = attempts[-1]
    diagnostic = current['diagnosis']
    stage = state['stage_index']
    signature = digest([stage, diagnostic['code'], diagnostic['category'],
                        _normalized(diagnostic['stage']), _normalized(diagnostic['message'])])
    previous = [a.get('progress', {}) for a in attempts[:-1]]
    repeated = next((i for i, item in enumerate(previous) if item.get('signature') == signature), None)
    regressed = bool(previous and previous[-1].get('stage_index', -1) > stage)
    stalled = regressed or repeated is not None
    # Corrections are indexed from the first retry. Keep all *attempted*
    # corrections so that a later resume cannot submit a known failed plan.
    used = len(attempts) - 1
    repairs = state['repairs']
    skipped = [p['digest'] for p in repairs[used:]] if stalled else []
    if stalled:
        del repairs[used:]
    current['progress'] = dict(stage_index=stage, signature=signature, stalled=stalled,
                               repeated_attempt=repeated, regressed=regressed, skipped_digests=skipped)


def validate_strategy(state):
    """Require a new explanation when the previous correction made no progress."""
    attempts = state.get('attempts', [])
    repairs = state['repairs']
    if not attempts or len(repairs) < len(attempts) or not attempts[-1].get('progress', {}).get('stalled'):
        return
    notes = state.get('repair_notes', {})
    note = notes.get(repairs[len(attempts) - 1]['digest'])
    if not isinstance(note, str) or not note.strip() or any(
            _normalized(note) == _normalized(notes.get(a['plan_digest'], '')) for a in attempts):
        raise ValueError('No progress. Provide a new diagnosis and explain the changed repair strategy')
