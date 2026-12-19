function markLabels(manual) {
    run(async () => {
        const ids = [...new Set(
            $('bulk').value
                .split(/[\r\n,;]+/)
                .flatMap(part => {
                    const id = up(part);
                    return byOrder.has(id) ||
                        own(ops.pending, id) ||
                        own(ops.resolved, id)
                        ? [id]
                        : id.split(/\s+/);
                })
                .filter(Boolean)
        )];

        const n = clone();

        let updated = 0;
        let already = 0;
        let unknown = [];

        for (const id of ids) {

            if (!safeId(id) ||
                (!byOrder.has(id) && !own(n.pending, id))) {
                unknown.push(id);
                continue;
            }

            if (own(n.resolved, id)) {
                already++;
                continue;
            }

            const rows = families.get(family(id)) || [];

            if (!manual && rows.some(progress)) {
                unknown.push(id + ' (already progressed)');
                continue;
            }

            let previous = n.pending[id];

            if (!previous) {

                if (!manual) {
                    unknown.push(id + ' (not pending)');
                    continue;
                }

                const exactRows = byOrder.get(id) || [];

                const awbs = [...new Set(
                    exactRows.map(r =>
                        norm(r['AWB Code']) || 'Not assigned'
                    )
                )];

                const awb = awbs.length === 1
                    ? awbs[0]
                    : '';

                previous = {
                    id,
                    awb,
                    time: now()
                };
            }

            n.resolved[id] = {
                id,
                state: 'LABEL UPDATED — unverified',
                time: now(),
                previous
            };

            delete n.pending[id];

            updated++;
        }

        await commit(n);

        $('bulkStatus').textContent =
            `Updated: ${updated} · Already updated: ${already} · Skipped: ${unknown.length}` +
            (unknown.length
                ? ' — ' + unknown.join(', ')
                : '');

        $('bulk').value = '';
    });
}

$('mark').onclick = () => markLabels(false);

$('markManual').onclick = () => {
    if (confirm(
        'Confirm these exact orders have already had their labels regenerated. This records work only, even for progressed or review shipments. It does not authorize dispatch. Continue?'
    )) {
        markLabels(true);
    }
};
