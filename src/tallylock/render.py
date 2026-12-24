"""Plain-language rendering of command reports. Exit codes never depend on this module."""
from __future__ import annotations

from decimal import Decimal
from fractions import Fraction
import re
import shlex

from .terminal import in_quotes, inside_quotes, located, named, printable

ENOUGH = 5  # Runs that give a useful range, as many as the gate wants on each side.
_CODES = {2: 'The input was invalid.', 3: 'Some needed evidence is missing.',
          4: 'The evidence uses an unsupported form.', 5: 'The command could not finish.',
          130: 'The command was interrupted.'}


def _failure(report, context):
    if context.get('waited'):
        return [f"Stopped waiting (exit {report['code']}). Every finished run is recorded.", *_waiting(context)]
    errors = report.get('errors', [])
    written = report['code'] != 2 or not any(error['stage'] == 'output' for error in errors)
    what = _CODES.get(report['code'], 'The command failed.') if written else 'The output could not be written.'
    return [f"Failed (exit {report['code']}). {what}", *[f"Detail: {error['message']}" for error in errors]]


def _verify(report, context):
    receipt = context.get('receipt') or 'RECEIPT'
    code = report['code']
    name = located(receipt)
    if context.get('there') is False:
        return [f'There is no file {name}.']
    if context.get('link'):
        return [f'{name} is a link. Give the file or folder itself.']
    if any(error['message'] == 'manifest is missing' for error in report.get('errors', [])):
        return [f'The folder {name} holds no receipt: there is no manifest.json in it. To check a receipt file, give the '
                'file itself.']
    if code == 2:
        head = 'Result: failed. The receipt does not match its recorded contents.'
    elif code == 3:
        head = 'Result: incomplete. Some needed evidence is missing.'
    elif code == 4:
        head = 'Result: incomplete. Some evidence uses an unsupported form.'
    elif code != 0:
        head = 'Result: the check could not run.'
    else:
        head = 'Result: passed. The receipt contents are intact.'
    lines = [head]
    artifacts = report.get('artifact_integrity') or {}
    records = report.get('record_integrity') or {}
    score = (report.get('score') or {}).get('state')
    if artifacts.get('files') is not None:
        lines.append(f"Checked: {artifacts['files']} files, {artifacts.get('bytes')} bytes, "
                     f"records {records.get('state')}, score {score}.")
    lines += [f"Detail: {error['message']}" for error in report.get('errors', [])]
    pow_check = report.get('provider_pow') or {}
    if pow_check.get('state') == 'checked':
        tip = pow_check['tip']['height']
        confirmations = min(tip - int(height) + 1 for height in pow_check['blocks_on_top'])
        agreed = 'both public services agreed' if pow_check.get('providers_agreed') else 'the services disagreed'
        lines.append(f"Timestamp: checked. {confirmations} later blocks confirm it, {agreed}, "
                     f"and the work was checked on this computer ({pow_check['freshness']['label']}).")
        lines.append('Not checked: full network consensus. Run your own node for that.')
    elif 'timestamp_checked' in report and not report['timestamp_checked']:
        lines.append('Timestamp: not checked.')
        lines.append(f'Next: tallylock verify {receipt} --online')
    elif report.get('policy') == 'integrity-only':
        lines.append('Timestamp: not checked (integrity-only policy).')
    else:
        lines.append(f"Timestamp: manifest {report['manifest_anchor']['state']}, "
                     f"result {report['result_anchor']['state']}.")
    lines.append('Not verified: who ran it, which model was used, or whether the run was honest.')
    return lines


def _inspect(report, context):
    receipt = context.get('receipt') or 'RECEIPT'
    lines = [f"Receipt {report['name']!r} is {report['local_state']}. Registration ID {report['registration_id']}."]
    if report['receipt_id'] is not None:
        names = ', '.join(named(item['path']) for item in report['inventory_preview'][:5])
        more = ' and more' if report['inventory_count'] > 5 else ''
        lines.append(f"Attempt {report['attempt_id']} ended {report['outcome']} with "
                     f"{report['inventory_count']} files: {names}{more}.")
        lines.append(f"Receipt ID {report['receipt_id']}.")
    states = [f"{target} {value['state']}" for target, value in report['proofs'].items()]
    lines.append('Timestamps: ' + ', '.join(states) + '.')
    lines.append('Not verified: this view only reads the receipt.')
    lines.append(f'Next: tallylock verify {receipt}')
    return lines


def _command(report, context):
    command = report['command']
    receipt = context.get('receipt') or report.get('output') or 'RECEIPT'
    if command == 'init':
        out = report['output']
        return [f'Created a new manifest at {out}.',
                f'Edit it, then freeze it with: tallylock pre-register {out} --receipt RECEIPT_DIR']
    if command == 'pre-register':
        lines = [f"Froze the plan. Registration ID {report['registration_id']}. Receipt folder: {report['output']}."]
        lines += _anchor_lines(report, receipt)
        lines.append(f'Next: tallylock seal {report["output"]} --artifacts OUTPUT_DIR')
        return lines
    if command in ('seal', 'recover-seal'):
        lines = [f"Sealed the outputs. Registration ID {report['registration_id']}. Receipt ID {report['receipt_id']}."]
        lines += _anchor_lines(report, receipt)
        lines.append(f'Next: tallylock verify {receipt}')
        return lines
    if command in ('anchor', 'upgrade'):
        lines = [f"Timestamp {command} finished for {receipt} (local state {report['local_state']})."]
        lines += _anchor_lines(report, receipt, force=True)
        lines.append(f'Next: tallylock upgrade {receipt}' if command == 'anchor' else f'Next: tallylock verify {receipt}')
        return lines
    if command == 'proof.create':
        return [f"Wrote an inclusion package to {report['output']}.",
                f'Next: tallylock verify --inclusion {report["output"]}']
    if command == 'evidence.export':
        return [f"Wrote chain evidence to {report['output']}.",
                f'Next: tallylock verify RECEIPT --chain-cache {report["output"]}']
    return [f'{command} finished with local state {report["local_state"]}.']


def _anchor_lines(report, receipt, force=False):
    state = report['anchor_action']['state']
    if state == 'not_requested' and not force:
        return []
    if state == 'returned':
        return ['Timestamp request sent. It may stay pending for a while.']
    return [f'Timestamp state: {state}.']


def _doctor(report, context):
    lines = []
    for item in report['checks']:
        lines.append(f"{item['id']} [{item['state']}] {item['message']}")
        if item['next']:
            lines.append(f"Next: {item['next']}")
    return lines


def _waiting(context):
    count = context.get('stamps_pending') or 0
    if not count:
        return []
    services = context.get('stamps_named')
    how = f", with --tsa URL for each of these services: {', '.join(services)}" if services else ''
    leave = context.get('stamps_list')
    return [f"{count} recorded {'run still waits' if count == 1 else 'runs still wait'} for a timestamp. "
            f'Finish it with: tallylock refresh{how}',
            *([] if leave is None else ['No score depends on it, but tallylock gate asks for a timestamp unless you pass '
                                        f'--no-require-timestamp. To go without it and stop this reminder, delete {leave}'])]


def _asked(report, what):
    """OpenTimestamps and the RFC 3161 services in one line. _waiting says what has not arrived."""
    anchor, instant = report['anchor'], report['instant']
    if anchor.get('submitted') or instant['state'] not in ('not_requested', 'failed'):
        return 'Timestamp: requested.'
    if anchor['state'] == instant['state'] == 'not_requested':
        return 'Timestamp: not requested.'
    return f'Timestamp: could not be requested now. The {what} is still recorded.'


def _sentence(text):
    """A message as a sentence of its own. A file name in front stays as it is."""
    return text[:1].upper() + text[1:] if re.match('(the|a|an|this|no|not|two|line|cannot|unknown) ', text) else text


def _failures(rows):
    """Why attempts of a repeat failed, each reason once."""
    runs = {}
    for row in rows:
        if row['outcome'] != 'completed':
            reason = str(row['reason'] or row['outcome']).removeprefix('import ')
            runs.setdefault(f"{reason}. {_sentence(row['import_message'])}" if row['import_message'] else f"{reason}.", []).append(row['seq'])
    lines = []
    for reason, seqs in list(runs.items())[:3]:
        names = [str(seq) for seq in seqs[:5]] + ([f"{len(seqs) - 5} more"] if len(seqs) > 5 else [])
        listed = names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"
        lines.append(f"{'Run' if len(names) == 1 else 'Runs'} {listed}: {reason}")
    return lines + ([f"{len(runs) - 3} more reasons."] if len(runs) > 4 else ["1 more reason."] if len(runs) == 4 else [])


def _not_started(stopped, stays=''):
    left = stopped['of'] - stopped['after']
    way = f" {stopped['next']}" if stopped['next'] else ''
    return (f"The other {f'{left} runs' if left > 1 else 'run'} would most likely end the same way, so {'they were' if left > 1 else 'it was'} "
            f"not started.{stays}{way}")


def _stays(stopped):
    """What a plan that goes on keeps. With a new lock or command there is a new plan, and nothing to say."""
    count = stopped['failed_runs']
    return '' if count is None else (f" If only --import changes, the runs go on in this record. Its {'failed run stays' if count == 1 else f'{count} failed runs stay'} "
                                     f"there, and tallylock gate then needs --max-failed-runs {count}.")


def stopped(report):
    """Why a repeat ended early, on one line."""
    reason = _sentence(report['repeat'][-1]['import_message'])
    return (f"Stopped after {report['stopped']['after']} of {report['stopped']['of']} runs. {reason}{'' if reason.endswith(('.', '?')) else '.'} "
            + _not_started(report['stopped'], _stays(report['stopped'])))


def _recorded(score, cases):
    """The cases that passed as a fraction, and a printed decimal as one. The eval's own line has all its digits."""
    places = len(str(score['denominator'])) - 1
    if cases or score['denominator'] != 10 ** places:
        return f"{score['numerator']}/{score['denominator']}"
    value = Decimal(score['numerator']).scaleb(-places)
    return f'{value:.{min(places, max(6, 3 - value.adjusted()))}f}'


def _failed_runs(seq, failed, them):
    """What the failed runs of a record that goes on mean for gate. them: how the sentence names all of its runs."""
    if not failed:
        return ''
    if failed == seq:
        return ' It failed.' if seq == 1 else ' All of them failed.'
    from .noise import FEWEST_RUNS
    if seq - failed < FEWEST_RUNS:  # The option alone does not help.
        return (f' {failed} of {them} failed. tallylock gate needs at least {FEWEST_RUNS} finished runs, and --max-failed-runs {failed}, to let this '
                'version pass.')
    return f' {failed} of {them} failed, so tallylock gate needs --max-failed-runs {failed} to let this version pass.'


def _run(report, context):
    from . import unseen
    notes = [*(unseen.sentences(report['unversioned'], len(report.get('repeat') or [1]), done=True, top=context.get('top'))
               if 'unversioned' in report else ()), *filter(None, (context.get('environment'),))]
    how = 'finished' if report['outcome'] == 'completed' else f"failed ({report['reason']})"
    if report['exit_code'] < 0:
        how = f"was stopped by signal {-report['exit_code']}"
    score = report['score']
    importing = str(report.get('reason') or '').startswith('import ')
    if importing:
        passed = ([f"Your command exited with code {report['exit_code']}."] if report['exit_code'] > 0
                  else [f"Exit code {report['code']}: the import failed."] if report['code'] else [])
    elif report.get('message') and report['exit_code'] == 0:
        passed = [f"Exit code {report['code']}: the run was not recorded in full."] if report['code'] else []
    else:
        passed = [f"Exit code {report['code']}, from your command{context.get('why', '.')}"] if report['code'] else []
    if report.get('repeat'):
        done, ran = sum(item['outcome'] == 'completed' for item in report['repeat']), len(report['repeat'])
        ended = f"{done} finished, {ran - done} failed."
        has = f"This record now has {report['seq']} run{'' if report['seq'] == 1 else 's'}."
        if 'stopped' in report:
            return [f"Stopped after {ran} of {report['stopped']['of']} runs: {ended}", *_failures(report['repeat']),
                    _not_started(report['stopped']), has, *_waiting(context), *passed, *notes,
                    'Next: change that, then start the runs again.' + _stays(report['stopped'])]
        failed = context.get('failed') or 0
        few = (f" {ENOUGH} or more {'finished runs ' if failed else ''}give a useful range." if failed < report['seq'] < ENOUGH + failed else '')
        full = [report['plan_full']['note']] if 'plan_full' in report else []
        return [f"Ran {ran} time{'' if ran == 1 else 's'}: {ended}", *_failures(report['repeat']),
                has + _failed_runs(report['seq'], failed, 'them') + few, *full, *_waiting(context),
                *passed, *notes, 'Next: tallylock score']
    if importing and report['exit_code'] >= 0:
        code = report['reason'][len('import '):]
        lines = [f"Import failed: {code}. {_sentence(report.get('import_message') or 'No further detail.')}",
                 f"The export was committed as failed attempt {report['seq']} of this record, so it still counts."]
        lines.append(_asked(report, 'attempt'))
        return lines + _waiting(context) + passed + notes + ['Next: tallylock score']
    lines = [f"Run {report['seq']} of this record {how}."]
    if report['outcome'] == 'completed':
        lines[0] += _failed_runs(report['seq'], context.get('failed'), f"its {report['seq']} runs")
    if score:
        lines.append(f"Score: {_recorded(score, context.get('cases'))}.")
    elif report['outcome'] == 'completed':
        lines.append("Score: none found. The warning above says what to do.")
    if report.get('message'):
        lines.insert(1, f"{'The outputs were' if 'outputs' in str(report['reason']) else 'Something was'} not stored: "
                        f"{report['message']}.")
    lines.append(_asked(report, 'run'))
    lines += _waiting(context) + passed + notes
    lines.append('Next: tallylock score')
    return lines


def _timestamps(report):
    if 'timestamps' not in report:
        return []
    checked = report['timestamps']
    if not checked['heads']:
        return ['Timestamps: this plan has no Bitcoin proofs to check.']
    lines = []
    for item in checked['heads']:
        seq = item['seq']
        if item['state'] == 'checked':
            lines.append(f"Head {seq}: checked. {item['confirmations']} later blocks confirm it.")
        elif item['state'] == 'pending':
            lines.append(f"Head {seq}: Bitcoin proof pending, run tallylock refresh.")
        elif item['state'] == 'too_few_confirmations':
            lines.append(f"Head {seq}: only {item['confirmations']} blocks confirm it so far, "
                         f"{checked['minimum_confirmations']} needed. Check again later.")
        elif item['state'] == 'skipped':
            lines.append(f"Head {seq}: not checked, {item['reason']}.")
        else:
            lines.append(f"Head {seq}: timestamp check failed. {item['reason']}")
    if checked['providers'] is not None:
        lines.append('Checked against two public block services. Full network consensus was not checked.')
    return lines


def _runs(plan, aborted):
    # The claim line counts an aborted run as failed, so the number of failed runs stays the same here.
    which = ('' if not aborted else f' ({aborted} of them aborted)' if aborted < plan['failed'] else
             ' (aborted)' if aborted == 1 else ' (all aborted)')
    return (f"{plan['attempts']} {'run' if plan['attempts'] == 1 else 'runs'}, {plan['completed']} completed, "
            f"{plan['failed']} failed{which}.")


def _best(plan, half, locked=False):
    """The best run and the mean. With a lock both are shares of the cases, so they stand in percent, as gate and compare have them."""
    name, best, mean = 'score', plan['best_display'], plan['mean_display']
    if locked:
        from .gatewords import rates
        name, (best, mean) = 'pass rate', rates(*(Fraction(plan[key]['numerator'], plan[key]['denominator']) for key in ('best', 'mean')))
    if plan['scored'] == 2:
        # The 95% range of two runs is often wider than the scale of the score. The claim line has it.
        spread, few = '', f" Two scored runs are too few to tell how far the {name} moves; {ENOUGH} or more make a useful range."
    else:
        spread, few = f" ± {_points(half) if locked else half}" if plan['interval'] else ' (one scored run, no range yet)', _few(plan)
    return f"Best {best}. Real {name} {mean}{spread}.{few}"


def _few(plan):
    """A range from fewer than ENOUGH runs mostly says how few they are."""
    if not 1 < plan['scored'] < ENOUGH:
        return ''
    return f" The range comes from only {plan['scored']} scored runs; {ENOUGH} or more make it useful."


def _one_line(command, limit=100):
    text = shlex.join(command).replace("'{seed}'", '{seed}')
    return text if len(text) <= limit else text[:limit - 3] + '...'


def _rate(share):
    """A recorded share in percent, as gate and compare write it."""
    from .gatewords import rates
    return rates(Fraction(share['numerator'], share['denominator']))[0]


def _cases(count):
    return f"{count} case{'' if count == 1 else 's'}"


def _points(text):
    """A difference between two shares, such as a range, in points: 0.075 is 7.5."""
    return f'{Decimal(text) * 100:.1f} point{"" if Decimal(text) == Decimal("0.01") else "s"}'


def _listed(plan):
    """What the list says of one record: its ID, when its last run started, its runs, its score, and its commit with the title."""
    from .compare import made_from
    from .local import when
    last, title = when({'started_at': plan['last_run_at']}), plan['commit_title']
    if plan['state'] != 'valid':
        time, runs, score = '', 'its record fails its check', plan['error']
    else:
        time = '' if not plan['attempts'] else 'time not kept' if last is None else f'{last.astimezone():%Y-%m-%d %H:%M}'
        runs = f"{plan['attempts']} {'run' if plan['attempts'] == 1 else 'runs'}" + (f", {plan['failed']} failed" if plan['failed'] else '')
        half = plan['half_display'] if plan['scored'] > 2 else None
        score = ('no score' if plan['mean'] is None else
                 f"score {plan['mean_display']}{'' if half is None else f' ± {half}'}" if plan['lock8'] is None else
                 f"pass rate {_rate(plan['mean'])}{'' if half is None else f' ± {_points(half)}'}")
    words = [item for item in plan['differs'] if not item.startswith(('lock ', 'no lock'))]  # The line above says the lock.
    return (plan['plan_id'][:8], time, runs, score, ', '.join(made_from(plan['commit'], plan['uncommitted_changes'], words)),
            '' if title is None else f'"{inside_quotes(title if len(title) <= 50 else title[:47] + "...")}"')


def _plan_list(report, context):
    """One line for each record. Those under another lock stand in a group of their own, because their scores count other cases."""
    plans = report['plans']
    if not plans:
        return ['No runs recorded yet. Start with: tallylock run -- YOUR_COMMAND']
    rows, groups, one = list(map(_listed, plans)), {}, len(plans) == 1
    wide = [max(map(len, column)) for column in zip(*rows)]
    same = not one and len({tuple(plan['command']) for plan in plans}) == 1
    for plan, row in zip(plans, rows):
        cells = [cell.ljust(width) for cell, width in zip(row, wide) if width]
        groups.setdefault(plan['lock8'], []).append('  '.join([*cells, *([] if same else [_one_line(plan['command'])])]).rstrip())
    if len(groups) == 1:
        lines = [f"{len(plans)} {'record' if one else 'records, the one that ran last first'}:", *next(iter(groups.values()))]
    else:
        lines = [f'{len(plans)} records, grouped by their lock. In each group, the one that ran last comes first:']
        for lock, group in groups.items():
            plan = next(plan for plan in plans if plan['lock8'] == lock)
            lines.append('Without a lock:' if lock is None else f"Lock {lock} \"{inside_quotes(plan['lock'])}\", {_cases(plan['case_count'])}:")
            lines += [f'  {line}' for line in group]
    if same:
        lines.append(f"All have the same command: {_one_line(plans[0]['command'])}")
    if any(row[1] == 'time not kept' for row in rows):
        lines.append('Time not kept: the last run was made with a version before 0.3.6, or the file with its time is not here.'
                     + ('' if one else ' Records without a time stand last, by the time of their files.'))
    return lines + ([context['next']] if context.get('next') else [])


def _score(report, context):
    plan = report['plan']
    lines = [f"Plan {plan['plan_id'][:8]}: {_runs(plan, report['aborted'])}"]
    if plan['best'] is not None:
        lines.append(_best(plan, report['half_display'], locked='import' in report))
    if report.get('failures'):
        from . import failures
        none = ['None of these runs gave results.'] if report.get('import') and not plan['completed'] else []
        lines.append(' '.join([*none, *failures.sentences(report['failures'], plan['attempts'], show=named)]))
    lines += filter(None, (report.get('tool_note'), report['records_note'], context.get('environment')))
    if report['plans_in_repo'] > 1:
        lines += [f"Command: {_one_line(report['command'], 1000)}",
                  f"This folder has {report['plans_in_repo']} records. Each change of the code, the command or the config "
                  'starts a new one. To list them: tallylock score --all']
    if plan['best'] is None and not report.get('import'):
        from .scorehint import EXAMPLE
        lines += ['No finished run of this record has a score, so there is no claim line to paste yet.', *(
            context.get('tool') or [f'Make your eval print a line like this one, then run it again:  {EXAMPLE}'])]
    elif report['claim'] and not report.get('claim_set'):
        lines += ['Claim line to paste:', report['claim']]
    if report.get('trust'):
        lines += report['trust']
    if report.get('claim_set'):
        lines += ['Claim line to paste (values recorded in the export format, not checked as true):', report['claim_set']]
    elif report.get('import', {}).get('state') == 'inconsistent':
        lines.append(f"Import row: inconsistent: {report['import']['reason']}.")
    return lines + _timestamps(report)


def _check(report):
    if report['verdict'] == 'match':
        lines, seq, now = ['Claim checked: every number matches the recorded runs.'], report['seq'], report.get('attempts') or 0
        if now > seq:
            lines.append(f"It covers {'run 1' if seq == 1 else f'runs 1 to {seq}'}. The plan has {now} runs now, so this line is out of "
                         'date. tallylock score prints the new one.')
        return lines + _timestamps(report)
    if report['verdict'] == 'not_found':
        if any(item['field'] == 'ledger' for item in report['reasons']):
            return ['Claim not found: the record is here, but not the run list that this line names. The line may come from a newer copy of '
                    'this record. Get the newest one, or ask for the receipt file and check that: tallylock verify FILE']
        return ['Claim not found: that plan is not in this repository. It is in the folder .tallylock of the repository where the '
                'runs were made, if its owner committed it. Or ask for the receipt file and check that: tallylock verify FILE']
    broken = next((item['detail'] for item in report['reasons'] if 'detail' in item), None)
    if broken is not None:
        return ['Claim not checked: the record itself fails its check, so its numbers cannot be trusted.', f'- {broken}']
    lines, several = ['Claim does not match the recorded runs:'], len(report.get('segments', ())) > 1
    lines += [f"- {'segment ' + str(item['segment']) + ' ' if several else ''}{item['field']}: "
              f"claimed {item['claimed']}, recorded {item['actual']}" for item in report['reasons']]
    if all(item['field'] == 'plans' for item in report['reasons']):
        lines.append('Everything else in this line matches. The count of records can differ because one was deleted or is in another '
                     'folder, or after a merge of two folders.')
    return lines


NAMED = 10  # The most records to name in one line.


def _refresh(report, context):
    count, left = len(report['plans']), [plan['plan_id'][:8] for plan in report['plans'] if not plan['asked']]
    lines = [f"Checked {count} record{'' if count == 1 else 's'}."]
    lines += [f"- Record {plan['plan_id'][:8]}: timestamps refreshed." for plan in report['plans'] if plan['asked']]
    if left:
        one, more = len(left) == 1, f' and {len(left) - NAMED} more' if len(left) > NAMED else ''
        lines.append(f"No new timestamp was asked for {'1 record, because its last run' if one else f'{len(left)} records, because their last runs'} "
                     f"asked for none, as far as this folder knows: {', '.join(left[:NAMED])}{more}. To ask for "
                     f"{'it' if one else 'one of them'}: tallylock refresh --plan {left[0] if one else 'ID'}")
    return lines + _waiting(context)


def _export(report):
    kind = {'bundle': 'bundle', 'intoto': 'in-toto statement', 'receipt': 'receipt file'}[report['kind']]
    lines = [f"Wrote the plan {report['plan_id'][:8]} {kind} to {located(report['out'])}."]
    if report['kind'] == 'receipt':
        held, most = report['attempts_in_file'], report['max_attempts']
        lines.append(f"It holds {'the 1 run' if held == 1 else f'all {held} runs'} recorded so far"
                     f"{f' (this plan allows {most})' if held < most else ''}. Check it with: tallylock verify {located(report['out'])}")
    lines += [report[name] for name in ('note', 'title_note', 'missing_runs_note', 'records_note') if report.get(name)]
    return lines


SHOWN_TOKENS = 5
# What is wrong with a token, by its kind in PROTOCOL.md. web/verify/proofs.js holds the same words.
_TOKEN_WORDS = {
    'malformed': 'is not a readable timestamp reply',
    'rejected': 'holds a refusal, not a timestamp',
    'unsupported': 'uses an algorithm, a key or a version that this check does not accept',
    'digest': 'was changed after it was signed',
    'untrusted': 'is not signed by a service that this check trusts',
    'binding': 'does not name its signing certificate correctly',
    'signature': 'has a signature that is not valid',
    'expired': 'was signed with a certificate that was not valid at that time',
}


def _bad_tokens(row):
    """A person must see every timestamp that failed, also when another one is good."""
    bad, seen = [], {}
    for item in row.get('tokens') or []:
        number = seen[item['seq']] = seen.get(item['seq'], 0) + 1
        if item['state'] != 'verified':
            bad.append(f"A timestamp in this file does not check out: timestamp {number} of attempt {item['seq']} "
                       f"{_TOKEN_WORDS.get(item['reason'], 'failed its check')} ({item['reason']}).")
    if len(bad) > SHOWN_TOKENS:
        bad[SHOWN_TOKENS:] = [f"{len(bad) - SHOWN_TOKENS} more {'does' if len(bad) == SHOWN_TOKENS + 1 else 'do'} not check out either."]
    if bad and row['state'] in ('checked', 'older_head'):
        bad.append('The time below comes from another timestamp, and that one checks out.')
    return bad


# The first line for a receipt file, one sentence for the whole answer: one of these when something is wrong, else that of
# _opening(). The page says the same: a test on each side reads tests/vectors/display/verdict.json.
_VERDICTS = {
    'claim': 'The recorded runs are intact, but the claim in this file does not match them.',
    'not_a_claim': 'The recorded runs are intact, but the claim in this file is not a TallyLock claim line.',
    'timestamp': 'The recorded runs are intact, but a timestamp in this file is damaged or not genuine.',
    'import': 'The recorded runs are intact, but the import check of this file failed.',
    'export': 'The recorded runs are intact, but the case results do not follow from the export in this file.',
    'unchecked': 'The recorded runs are intact, but some of the proofs in this file could not be checked.',
}
# export checks each file before it writes it, so one that does not pass is no longer as it was. A bad form alone also comes
# from a download that went wrong.
_CHANGED, _DAMAGED = 'This file was changed after it was made', 'This file is damaged or not complete'
_BROKEN = {
    'malformed': (_DAMAGED, 'it is not in the form of a receipt file'),
    'plan_invalid': (_CHANGED, 'its plan was changed or is not valid'),
    'duplicated': (_CHANGED, 'a recorded run is in it twice'),
    'removed': (_CHANGED, 'a recorded run is missing'),
    'reordered': (_CHANGED, 'its recorded runs are out of order'),
    'edited': (_CHANGED, 'a recorded result or entry was changed or is missing'),
    'too_many': (_CHANGED, 'it holds more runs than its record has room for'),
    'receipt_invalid': (_CHANGED, 'the record of a run was changed or is not valid'),
    'artifact_mismatch': (_CHANGED, 'a score file or an output file was changed or is missing'),
    'head_invalid': (_DAMAGED, 'a timestamp entry is not in the right form, or it belongs to a run that is not in the file'),
    'label_invalid': (_DAMAGED, 'its label is not in the right form'),
}
# Whatever the reason: a file of a later version gets here with nobody having changed it.
_OTHER_FORMAT = ('This file is damaged, or a later version of TallyLock made it',
                 'a format name in it is not one that this version knows')
_UNSUPPORTED = {
    'too_large': 'it is larger than the limit of 16 MiB',
    'unsupported': 'its plan is of a kind that this version does not know',
}


def _place(row):
    where = ', '.join(part for part in (f"attempt {row['seq']}" if row['seq'] is not None else None, row['field']) if part)
    return f"{row['reason']} at {where}" if where else row['reason']


def _broken(report):
    """What a stranger needs to know about a file that did not pass, and why."""
    return _OTHER_FORMAT if (report['field'] or '').rpartition('.')[2] == 'format' else _BROKEN[report['reason']]


_MONTHS = ('January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December')


def _day(time):
    """The day of a time like 2026-11-08T04:16:21Z, in UTC as the time is."""
    return f"{int(time[8:10])} {_MONTHS[int(time[5:7]) - 1]} {time[:4]}"


def _checked(report):
    """The signature and the Bitcoin block that count: each for the newest run that it covers (seq), or None."""
    from .receipt import _moment
    time, bitcoin = report['time'], report['bitcoin']
    signed = [item for item in time.get('tokens', []) if item['state'] == 'verified' and item['seq'] == time.get('seq')]
    return (min(signed, key=_moment, default=None),
            next((head for head in bitcoin.get('heads', []) if head['seq'] == bitcoin.get('seq')), None))


def _opening(runs, allowed, claim, signed, block):
    """The first line when nothing is wrong, and the lines right below it, by name. A time counts only when it was checked: without
    one a file that was rewritten from start to end looks the same."""
    from .headers import _timestamp
    these, have, its = ('this run', 'it has', 'run') if runs == 1 else ('these runs', 'they have', 'runs')
    here = None if runs < allowed else ('The one run of this record is here' if runs == 1 else
                                        f'All {runs} runs of this record are here')
    fit = here or ('1 run whose parts fit together' if runs == 1 else f'{runs} runs that fit together')
    covered = max((item['seq'] for item in (signed, block) if item), default=0)
    by_name = signed if signed and signed['seq'] == covered else None
    since = f"not changed since {_day(by_name['time'] if by_name else _timestamp(block['time']))}." if covered else None
    lines = {}
    if covered == runs:
        lines['first'] = (f'{here}, and {have} {since}' if here else
                          f"{'This run has' if runs == 1 else f'These {runs} runs have'} {since}")
        lines['time'] = (f"Signed at {by_name['time'][:10]} {by_name['time'][11:16]} UTC by {by_name['signer']}. The date is that "
                         "service's word." if by_name else
                         f"The date is that of Bitcoin block {block['height']}, which holds a hash of {these}.")
        if by_name and block and block['seq'] == runs:
            lines['block'] = f"A Bitcoin block of {_day(_timestamp(block['time']))} holds a hash of {these} too."
    elif covered:
        lines['first'] = f'{fit}, but the newest has no checked time.'
        lines['time'] = (f"The first {'run has' if covered == 1 else f'{covered} runs have'} {since} If somebody rewrote what came "
                         "later, it would look the same.")
    else:
        lines['first'] = f'{fit}, but with no checked time.'
        lines['time'] = 'A file that somebody rewrote from start to end would look the same.'
    if runs < allowed:
        lines['left_out'] = (f"This record has room for {allowed} runs, and {runs} {'is' if runs == 1 else 'are'} in this file. Later "
                             "runs may have been left out.")
    lines['limits'] = 'This file does not show who ran this, what really ran, or how many other tries there were.'
    lines['claim'] = 'This file makes no claim.' if claim == 'no_claim' else f'The claim in this file matches its {its}.'
    return lines


def _verdict(report):
    """What is wrong, the worst first, in the order of docs/PROTOCOL.md: a key of _VERDICTS, or good or no_claim."""
    from .receipt import damaged
    claim = report['claim']['state']
    if (report.get('import') or {}).get('state') == 'inconsistent':
        return 'import'
    if any(item['state'] == 'differs' for item in report.get('reimport', [])):
        return 'export'
    if report.get('proof_mismatch_kind') is not None:
        return 'timestamp'
    if claim in ('mismatch', 'not_a_claim'):
        return 'claim' if claim == 'mismatch' else claim
    if damaged(report['time']):
        return 'timestamp'
    if 'unsupported' in (report['time']['state'], report['bitcoin']['state']):
        return 'unchecked'
    return 'no_claim' if claim == 'no_claim' else 'good'


def _figures(report, found, verdict):
    """What the runs in the file add up to, in the words of tallylock score. Case results that failed their check give
    no numbers."""
    if found is None:
        return []
    plan = found['plan']
    lines = [_runs(plan, found['aborted'])]
    if verdict not in ('import', 'export'):
        if found['claims'] is not None:
            rate, *others = found['claims']
            lines += [f"{text[0].upper()}{text[1:]}." for text in
                      (f"{rate}; {report['committed']['lock']['case_count']} cases", *others)]
            lines[1] += _few(plan)
        else:
            lines[0] += ' ' + ('No finished run has a score.' if plan['best'] is None else _best(plan, found['half_display']))
    if report['claim']['state'] == 'mismatch':
        lines[0] = f'The runs in this file give: {lines[0]}'
    return lines


def _instead(claim):
    """What the claim says where it does not match, one line for each part of it."""
    about = {'pass_rate': ' about the pass rate', 'cost': ' about the cost', 'intervention': ' about human interventions'}
    words = {'mean': 'real score', 'half': 'range', 'plan_number': 'plan number'}
    lines = []
    for part in claim['segments']:
        if part['reasons']:
            plain = part['type'] == 'classic'
            said = '; '.join(f"{words.get(item['field'], item['field']) if plain else item['field']} {item['claimed']}, "
                             f"not {item['actual']}" for item in part['reasons'])
            lines.append(f"The claim says instead{about.get(part['type'], '')}: {said}.")
    return lines


# The page says these too. The second one for the label is for a file whose signed label was checked: the signature covers
# the whole file.
_NOT_FINISHED = 'The Bitcoin proof for the newest run is not finished yet. That is normal for some hours after a run.'
_LABEL_WORDS = 'Title and submitter are the words of whoever made the file, and a change in them would not show here.'
_LABEL_WORDS_SIGNED = 'Title and submitter are the words of whoever made the file.'


def _not_finished(bitcoin, newest):
    """A fresh Bitcoin proof is no failed one, and exit 3 alone reads like that."""
    state = next((head['state'] for head in bitcoin['heads'] if head['seq'] == newest), None)
    return [_NOT_FINISHED] if bitcoin['checked_against'] is not None and state in ('pending', 'insufficient_confirmations') else []


def _label_line(report):
    label = report['label']
    return (f"Label supplied by the file, not checked: {in_quotes(label['title'])} from {in_quotes(label['submitted_by'])}. "
            f"{_LABEL_WORDS if report.get('signed_label') is None else _LABEL_WORDS_SIGNED}")


def _receipt_file(report, context):
    from .receipt import CONSISTENT, WRITES_ONE
    if context.get('foreign'):
        return [f"This is not a receipt file ({_place(report)}). {WRITES_ONE}", f"Detail: {report['message']}"]
    if report['integrity'] != 'intact':
        opening, why = (('This version of TallyLock cannot check this file', _UNSUPPORTED[report['reason']])
                        if report['integrity'] == 'unsupported' else _broken(report))
        return [f"{opening}: {why} ({_place(report)}).", f"Detail: {report['message']}"]
    claim, verdict, found = report['claim'], _verdict(report), context.get('figures')
    fine = verdict not in _VERDICTS
    runs, allowed = report['attempts_in_file'], report['max_attempts']
    if fine:
        lines = [*_opening(runs, allowed, claim['state'], *_checked(report)).values()]
        lines[2:2] = _not_finished(report['bitcoin'], runs)  # With the words about the date.
    else:
        lines = [_VERDICTS[verdict]]
    lines += [*_figures(report, found, verdict), *_instead(claim), *_bad_tokens(report['time']), _label_line(report),
              f"Plan {report['plan_id']}."]
    # The first lines of a file with nothing wrong say both of these already.
    if not fine:
        lines.append(report['completeness'])
        if report['consistency'] == CONSISTENT:
            lines.append(CONSISTENT)  # Else a timestamp was checked, and its own row below says the same.
    if report['recovered']:
        lines.append('Recovered after a crash: ' + ', '.join(f"attempt {seq}" for seq in report['recovered']) + '.')
    row = report.get('import') or {}
    if row.get('state') == 'inconsistent':
        lines.append(f"Import: inconsistent: {_place(row)}.")
    elif row.get('state') == 'consistent':
        lines.append('Import: consistent.')
    if report.get('trust'):
        lines += report['trust'][:3]
    lock = report['committed'].get('lock')
    if lock:
        tool = f", tool reference {in_quotes(lock['tool_ref'])} (declared)" if lock['tool_ref'] else ''
        lines.append(f"{lock['note']} Set {in_quotes(lock['name'])}, {lock['case_count']} cases, lock {lock['lock8']}, "
                     f"{lock['profile']}{tool}.")
    if report.get('identical_case_results'):
        pairs = report['identical_case_results']
        seqs = ', '.join(str(item['seq']) for item in pairs)
        same = ', '.join(f"{item['seq']} as {item['same_as']}" for item in pairs)
        one = len(pairs) == 1
        lines.append(f"{'Attempt' if one else 'Attempts'} {seqs} {'has' if one else 'have'} the same case results as "
                     f"{'an earlier attempt' if one else 'earlier attempts'} ({same}). This can mean a fully "
                     "repeatable system or the same results imported twice; this check cannot tell which.")
    words = {'match': 'receipt fields match.', 'no_claim': 'no claim.', 'not_a_claim': 'not a TallyLock claim line.',
             'not_checked': 'not checked, because the import row is inconsistent.'}
    if claim['state'] in words and not fine and verdict != 'not_a_claim':
        lines.append(f"Claim: {words[claim['state']]}")
    lines.append(claim['note'] if found is None else
                 f"{'This record' if fine else 'This file does not show how many other records were made. This one'} is number "
                 f"{found['plan']['plan_number']} in the folder that it comes from, and a new folder starts at 1.")
    for item in report.get('reimport', []):
        lines.append(f"Attempt {item['seq']}: {item['text']}.")
    if report.get('proof_mismatch'):
        lines.append(f"Timestamps: {report['proof_mismatch']}.")
    else:
        lines += [f"Time (RFC 3161): {report['time']['text']}", f"Bitcoin: {report['bitcoin']['text']}"]
    lines.append(f"Other output files: {report['artifacts']['other']}.")
    lines.append('Committed in the plan, not proof it is true: ' + ' '.join(report['committed']['argv']))
    if report.get('signed_label') is not None:
        from . import label
        lines += ['Signed label:'] + ['  ' + line for line in label.human_lines(report['signed_label'])]
    elif report.get('signed_label_file'):
        lines.append("A signed label sits next to this file and was not checked. Run: `tallylock label verify "
                     "RECEIPT LABEL --identity ... --issuer ...`")
    if report['code'] == 3 and (report.get('signed_label') is not None or fine):
        lines.append('Exit 3 because: ' + _exit_three(report))
    return lines


def _exit_three(report):
    # V-6a: the row that set exit 3.
    from .receipt import damaged
    if report['claim']['state'] in ('mismatch', 'not_a_claim'):
        return 'the claim line does not match this file.'
    if damaged(report['time']):
        return 'a timestamp in this file is damaged or not genuine.'
    if report['bitcoin'].get('checked_against') is not None and report['bitcoin']['state'] != 'anchored':
        return f"the Bitcoin check you asked for did not confirm attempt {report['attempts_in_file']}."
    return "the signed label's signer is not the one you named."


def _registry_entry(report):
    lines = [f"Added {in_quotes(report['title'])} to the registry.", f"Claim: {report['claim']}"]
    if report.get('stored'):
        lines.append(f"Stored as a {report['stored']}")
    return lines


def _registry_migration(report):
    verb = 'Would convert' if report['dry_run'] else 'Converted'
    lines = [f"{verb} {len(report['migrated'])} plan-folder entries to receipt files; "
             f"{report['already_receipts']} were receipt files already."]
    lines += [f"- {item['plan_id'][:8]} stays a plan folder: {item['reason']}" for item in report['kept_as_folders']]
    return lines


def _registry_check(report):
    lines = [f"Registry: {report['verified']} entries checked, {report['failed']} failed."]
    lines += [f"- {item['plan_id'][:8]}: {item.get('reason', 'failed')}" for item in report['entries'] if not item['ok']]
    lines += [f"- {named(item['name'])}: {item['reason']}" for item in report.get('leftovers', [])]
    return lines


def _board(report):
    lines = [f"Board written to {report['out']}: {report['rows']} entries, {report['excluded']} could not be checked."]
    if report['check_links']:
        lines.append(f"Its links to the check page name github.com/{report['check_links']}. They work for others once that repository is public "
                     "and your commits are pushed.")
    return lines


def _sides(report):
    """What is compared with what, before anything else. A file that cannot be read has no plan to name."""
    lines = [report['sides']] if report.get('sides') else []
    return lines + ([f"Warning: {report['order']}"] if report.get('order') else [])


def _compare(report):
    from .gatewords import metrics_lines
    return _sides(report) + metrics_lines(report) + list(report.get('plain') or [f"Verdict: {report.get('verdict')}."])


def _lock_new(report):
    lines = [f"Wrote the lock to {report['out']}.",
             f"Lock {report['lock8']}: {report['case_count']} cases, profile {report['profile']}.",
             f"Full digest: {report['lock_sha256']}."]
    if report['cases'] is not None:
        from .gatewords import SHOWN_CASES, moved_lines
        moved = moved_lines(report['cases'], 'the old lock', str, SHOWN_CASES)
        lines += [line for block in moved for line in block] or ['The cases are the same as in the old lock.']
        if report['cases']['gone']['count']:
            lines += ['A check that has the old lock as its baseline accepts this one with the line:', f"on-lock-change: accept:{report['lock_sha256']}"]
    lines += [report['needs']] if report['needs'] else []
    lines += [f"Warning: {text}" for text in report['warnings']]
    lines.append(f"Next: tallylock run --repeat 5 --lock {located(report['out'])} --import {report['profile']}:RESULTS -- YOUR EVAL")
    return lines


def _import_check(report):
    if report['reason'] is not None:
        return [f"Check failed: {report['reason']}. {_sentence(report['message'])}",
                'Nothing was recorded. A real import of this export would be committed as a failed attempt.',
                'Exit code 2: the import would fail.']
    results = report['case_results']
    verdicts = results['verdict']
    counts = ', '.join(f"{verdicts.count(word)} {word}{'s' if word == 'error' and verdicts.count(word) > 1 else ''}"
                       for word in ('pass', 'fail', 'error', 'missing') if word in verdicts)
    aggregate = results['aggregate']
    lines = ['Check passed: this export would import. Nothing was recorded.',
             f"It would record {aggregate['numerator']} of {aggregate['denominator']} cases passing ({counts}).",
             'Checked against the plan this import would use, including its earlier imports (replays count only there).',
             'Exit code 0: the import would succeed.']
    if results.get('extra_rows'):
        rows = results['extra_rows']
        lines.insert(2, f"{rows} export {'row is' if rows == 1 else 'rows are'} not in the lock and would be ignored.")
    return lines


_NOT_COMPARABLE = {'not_valid': 'a receipt file is broken, or its import rows are inconsistent',
                   'no_lock': 'a receipt file has no lock or no consistent import',
                   'different_lock': 'the two receipt files were built from different locks'}


def _claim_compare(report, context):
    from .gate import plain
    from .gatewords import metrics_lines, new_lock_lines, no_receipt
    names = (('pass_rate', 'Pass rate', ('mean', 'worst')), ('cost', 'Cost', ('per', 'worst')),
             ('interventions', 'Interventions', ('rate', 'worst')))
    lines = _sides(report) + metrics_lines(report)
    for key, title, tests in names:
        if key not in report:
            continue
        item = report[key]
        detail = ', '.join(f"{'headline' if test in ('mean', 'per', 'rate') else test} {item[test]}"
                           for test in tests if test in item)
        lines.append(f"{title}: {item['state']}" + (f" ({detail})." if detail else '.'))
    if report['reason'] is not None:
        foreign = context.get('foreign')
        lines.append(f"Not comparable: {no_receipt(foreign) if foreign else _NOT_COMPARABLE[report['reason']] + '.'}")
        lines += new_lock_lines(report, plain)
    for side in ('baseline', 'candidate'):
        counts = report.get(side)
        if counts:
            lines.append(f"{side.capitalize()}: {counts['runs']} {'run' if counts['runs'] == 1 else 'runs'}, {counts['completed']} completed, "
                         f"{counts['failed']} failed.")
    lines.append('Exit code 0: the candidate is not worse on any claim type.' if report['code'] == 0 else
                 f"Exit code {report['code']}: at least one claim type is worse, unknown or not comparable.")
    return lines


def _demo(report):
    kept = (f"Everything is in {report['kept']}: the eval, its git repository and every recorded run." if report['kept']
            else 'The demo worked in a temporary folder, which is gone now. Keep one with: tallylock demo --keep DIR')
    return ['', 'Done. That is TallyLock: every run counted, the real score, noise ignored, and a worse version stopped.', kept,
            'Long output was cut here. All of it is in the report of: tallylock demo --json',
            'Next, in your own repository: tallylock run --repeat 5 -- YOUR_EVAL_COMMAND']


def _adapter(report):
    if report['kind'] == 'inspect':
        return [f"Read {len(report['records'])} attempts from the Inspect log. They are declared, not signed."]
    result = report['result']
    if result['ok']:
        return [f"proofbundle checked: {result['trust']}."]
    return [f"proofbundle rejected: {result['reason']}."]


def _noise_compare(report, context):
    from . import gate, gatewords
    return _sides(report) + gatewords.compare_lines(report, gate.plain, context.get('foreign', ()))


def _gate(report, context):
    from .gate import human_lines
    return human_lines(report, context.get('gate_numbers'), context.get('gate_files'))


def _merge_ledger(report):
    if report['code'] != 0:
        where = f" at {named(report['path'])}" if report['path'] else ''
        plan = f"plan {report['plan_id'][:8]}" if report['plan_id'] else 'the store'
        return [f"Refused (ledger_conflict, {report['kind']}): {plan}{where}. {report['message']}.",
                ('The later store is not an append-only extension of the earlier one.' if report['check'] else
                 'The merge was written, then the merged plan failed its ledger check. Restore the folder from its '
                 'copy.' if report.get('written') else 'Nothing was written.'),
                *(['Both folders hold this record, with different runs, and no command puts them together. Other records can be taken over one at '
                   'a time: tallylock export RECORD_ID --out one, in the folder that they come from. Then: tallylock merge-ledger --from one '
                   '--into FOLDER'] if report['kind'] == 'ledger_not_prefix' and not report['check'] else ()),
                'Exit code 3.']
    lines = []
    for item in report['plans']:
        added = len(item['attempts_added'])
        words = {'added': 'new plan', 'appended': 'appended', 'unchanged': 'unchanged'}[item['state']]
        mode = ', stored redacted' if item['redacted'] else ''
        lines.append(f"Plan {item['plan_id'][:8]}: {words}, {added} new {'attempt' if added == 1 else 'attempts'}"
                     f"{mode}.")
    if not lines:
        lines.append('No plans to merge.')
    lines.append('Check passed: the later store only adds to the earlier one. Nothing was written.'
                 if report['check'] else 'Merged append-only. Exit code 0.')
    return lines


def _label(report):
    from . import label
    return label.human_lines(report)


def _share(report):
    from . import share
    return share.human_lines(report)


def _capabilities(report):
    names = [item['name'] for item in report['commands'] if item['status'] == 'available']
    return [f"{len(names)} commands: " + ', '.join(names) + '.', 'Use --json for the full machine-readable list.']


_HUB = {'tallylock.demo.v1': _demo, 'tallylock.export.v1': _export,
        'tallylock.registry-entry.v1': _registry_entry, 'tallylock.registry-verification.v1': _registry_check,
        'tallylock.registry-migration.v1': _registry_migration,
        'tallylock.board.v1': _board, 'tallylock.lock-new.v1': _lock_new,
        'tallylock.import-check.v1': _import_check, 'tallylock.compare.v1': _compare, 'tallylock.adapter-import.v1': _adapter,
        'tallylock.label-verify.v1': lambda report: _label(report),
        'tallylock.label-sign.v1': lambda report: _label(report),
        'tallylock.share.v1': _share,
        'tallylock.capabilities.v1': _capabilities, 'tallylock.merge-ledger.v1': _merge_ledger, 'tallylock.agent-guide.v1': lambda report: report['markdown'].rstrip().split('\n')}


def human(report, context=None):
    """The whole text for a person. Each item of lines is one line: printable() escapes what a value brought along."""
    context = context or {}
    kind = report.get('format')
    if kind == 'tallylock.doctor.v1':
        lines = _doctor(report, context)
    elif kind == 'prove.verification.v1':
        lines = _verify(report, context)
    elif kind == 'prove.inspection.v1':
        lines = _inspect(report, context)
    elif kind == 'tallylock.run.v1':
        lines = _run(report, context)
    elif kind == 'tallylock.score.v1':
        lines = _score(report, context)
    elif kind == 'tallylock.plan-list.v1':
        lines = _plan_list(report, context)
    elif kind == 'tallylock.claim-check.v1':
        lines = _check(report)
    elif kind == 'tallylock.receipt-verification.v1':
        lines = _receipt_file(report, context)
    elif kind in ('tallylock.release-gate.v1', 'tallylock.release-gate.v2'):
        lines = _gate(report, context)
    elif kind == 'tallylock.refresh.v1':
        lines = _refresh(report, context)
    elif kind == 'tallylock.claim-compare.v1':
        lines = _claim_compare(report, context)
    elif kind == 'tallylock.claim-compare.v2':
        lines = _noise_compare(report, context)
    elif kind in _HUB:
        lines = _HUB[kind](report)
    elif kind == 'prove.command.v1' and report['code'] == 0:
        lines = _command(report, context)
    elif kind == 'prove.command.v1':
        lines = _failure(report, context)
    else:
        lines = [f"Finished with exit {report.get('code')}."]
    return '\n'.join(map(printable, lines)) + '\n'
