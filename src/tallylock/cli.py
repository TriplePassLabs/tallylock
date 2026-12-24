"""Explicit data-only commands over the accepted receipt and evidence APIs."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import sys
import time

from . import __version__
from .errors import Exists, TallyLockError
from .terminal import located, named, printable


LIMITATIONS = [
    "Receipt integrity does not prove honest execution or model identity.",
    "Timestamp submission is not completed anchoring; presence is unverified without independently selected chain evidence.",
]
PROFILES = ['phoenix-experiment-v1', 'langsmith-runs-v1', 'braintrust-events-v1', 'deepeval-test-run-v1', 'otlp-json-v1',
            'cases-jsonl-v1', 'inspect-log-v1', 'promptfoo-results-v1', 'deepeval-test-run-v2']
COMMANDS = {'init', 'pre-register', 'seal', 'anchor', 'upgrade', 'verify', 'inspect',
            'recover-seal', 'recover-lock', 'doctor', 'run', 'score', 'check', 'refresh', 'export',
            'board', 'compare', 'capabilities', 'agent-guide', 'import', 'gate', 'merge-ledger', 'share', 'demo'}


class _Formatter(argparse.HelpFormatter):
    # Python 3.14 probes stdout for color on every formatter, which fails once stdout is closed.
    def _set_color(self, color, **kwargs):
        super()._set_color(False, **kwargs)


class _Parser(argparse.ArgumentParser):
    def __init__(self, *args, **kwargs):
        kwargs['allow_abbrev'] = False
        kwargs.setdefault('formatter_class', _Formatter)
        super().__init__(*args, **kwargs)

    def error(self, message):
        raise _Shown(_mistake(self, message, self.prog), code=2)

    def format_help(self):
        """With the words of the capabilities list, which a test keeps in step with this parser."""
        from . import capabilities
        name = self.prog.partition(' ')[2]
        for command in capabilities.capabilities()['commands']:
            if command['name'] == name:
                words = {item['name']: item['summary'] for item in command['arguments']}
                words.update((flag, item['summary']) for item in command['options'] for flag in item['flags'])
                for action in self._actions:
                    text = words.get(action.option_strings[0] if action.option_strings else action.dest)
                    action.help = action.help or text and text.replace('%', '%%')
                self.description, self.epilog = command['summary'], command.get('note')
        return super().format_help()


def _nearest(typed, choices):
    """The choice that was probably meant, or None. People type the name of a tool, and an import profile has more behind it."""
    import difflib
    word, tools = re.sub(r"[^a-z0-9]", "", typed.lower()), {choice.partition("-")[0]: choice for choice in choices}
    found = [choice for tool, choice in tools.items() if word.startswith(tool) or word in choice.replace("-", "")]
    if len(found) != 1:
        found = (difflib.get_close_matches(typed.lower(), choices, 1)
                 or [tools[tool] for tool in difflib.get_close_matches(word, tools, 1, cutoff=0.75)])
    return found[0] if found else None


def _mistake(parser, message, prog):
    """What was wrong with the arguments, in this program's own names only.

    argparse repeats what was typed, and that can be a secret. The words here come from the parser."""
    import difflib
    options = parser._option_string_actions
    lists = {"/".join(action.option_strings) or action.dest: action.choices for action in parser._actions
             if isinstance(action.choices, (list, tuple))}
    commands = next((action.choices for action in parser._actions if isinstance(action.choices, dict)), {})
    own = {name for action in parser._actions for name in (*action.option_strings, action.dest, action.metavar)}
    kind, _, rest = message.partition(": ")
    text = "Invalid command arguments"
    if kind == "the following arguments are required":
        text = f"Missing: {rest}" if set(rest.split(", ")) <= own else text
    elif match := re.fullmatch(r"one of the arguments (.+) is required", message):
        text = f"Missing: {' or '.join(match[1].split())}" if set(match[1].split()) <= own else text
    elif kind == "unrecognized arguments":
        flags = [word.partition("=")[0].lstrip("-") for word in rest.split() if word.startswith("-")]
        names = [name[2:] for name in options if name.startswith("--")]
        near = [f"--{name}" for flag in flags for name in difflib.get_close_matches(flag, names, 1)]
        text = ("There is an argument too many" if not flags else
                f"Unknown option. Did you mean {near[0]}?" if near else "Unknown option")
    elif rest.startswith("invalid choice: ") and commands:
        near = difflib.get_close_matches(rest.split("'")[1] if "'" in rest else "", commands, 1)
        text = f"Unknown command. Did you mean {prog} {near[0]}?" if near else "Unknown command"
    elif kind.startswith("argument ") and set(kind[len("argument "):].split("/")) <= own:
        text = f"The value of {kind[len('argument '):]} is missing or cannot be used"
        if (names := lists.get(kind[len("argument "):])) is not None:
            typed = re.match(r"invalid choice: (['\"])(.*?)\1 \(", rest)
            near = _nearest(typed[2], names) if typed else None
            text = f"The value of {kind[len('argument '):]} must be one of {', '.join(names)}" + (f". Did you mean {near}?" if near else "")
    return f"{text}{'' if text.endswith('?') else '.'} See: {prog} --help"


class _TopParser(_Parser):
    commands = None
    given = ()

    def parse_args(self, args=None, namespace=None):
        self.given = args
        return super().parse_args(args, namespace)

    def error(self, message):
        given = list(self.given or ())
        if '#' in (given[:given.index('--')] if '--' in given else given):  # zsh takes no comments in a terminal.
            raise _Shown("Your shell passed on the # as a word. If a comment begins there, leave it out.", code=2)
        # argparse reports what no command wanted here, at the top; the options to compare it with are the command's.
        parser, prog = self, self.prog
        for word in self.given if message.startswith("unrecognized arguments: ") else ():
            inner = next((a.choices for a in parser._actions if isinstance(a.choices, dict)), {}).get(word)
            if inner is None:
                break
            parser, prog = inner, inner.prog
        raise _Shown(_mistake(parser, message, prog), code=2)

    def format_help(self):
        from . import start
        return start.help_text(self.commands.help)


class _Commands:
    # Every command takes --json/--human, including the nested proof and evidence actions.
    def __init__(self, subparsers, common):
        self._subparsers, self._common, self.help = subparsers, common, {}

    def add_parser(self, name, **kwargs):
        self.help[name] = kwargs['help']
        return self._subparsers.add_parser(name, parents=[self._common], **kwargs)


def _integer(value):
    from .canonical import MAX_SAFE_INTEGER
    try:
        number = int(value)
    except (ValueError, TypeError):
        raise argparse.ArgumentTypeError('Expected an integer') from None
    if not 0 <= number <= MAX_SAFE_INTEGER:
        raise argparse.ArgumentTypeError('Expected a nonnegative safe integer')
    return number


def _positive(value):
    number = _integer(value)
    if number == 0:
        raise argparse.ArgumentTypeError('Expected a positive integer')
    return number


def _seconds(value):
    number = _positive(value)
    if number > 600:
        raise argparse.ArgumentTypeError('Expected a whole number of seconds from 1 to 600')
    return number


def _parser():
    parser = _TopParser(prog='tallylock')
    parser.add_argument('--version', action='version', version=__version__)
    common = _Parser(add_help=False)
    common.add_argument('--json', action='store_true', help='Print one JSON report line')
    common.add_argument('--human', action='store_true', help='Print a short plain-language summary')
    subparsers = parser.add_subparsers(dest='command', required=True, parser_class=_Parser)
    commands = parser.commands = _Commands(subparsers, common)
    init = commands.add_parser('init', help='Create a fresh editable manifest')
    init.add_argument('--out', required=True, type=_path)
    init.add_argument('--name', default='Evaluation receipt')
    register = commands.add_parser('pre-register', help='Freeze a data-only manifest')
    register.add_argument('manifest', type=_path)
    register.add_argument('--receipt', required=True, type=_path)
    register.add_argument('--anchor', choices=['ots'])
    seal = commands.add_parser('seal', help='Snapshot ordinary external output files')
    seal.add_argument('receipt', type=_path)
    seal.add_argument('--artifacts', type=_path)
    seal.add_argument('--attempt')
    seal.add_argument('--outcome', default='completed', choices=['completed', 'failed', 'aborted', 'budget_exceeded'])
    seal.add_argument('--reason')
    for option in ('events', 'roles', 'media-types', 'score-path', 'aggregate', 'metadata'):
        seal.add_argument('--' + option, type=None if option == 'score-path' else _path)
    seal.add_argument('--anchor', choices=['ots'])
    for name in ('anchor', 'upgrade'):
        action = commands.add_parser(name, help='Explicit timestamp action on frozen cores')
        action.add_argument('receipt', type=_path)
        action.add_argument('--target', choices=['all', 'manifest', 'result'], default='all')
    verify = commands.add_parser('verify', help='Read-only verification, offline unless --online')
    source = verify.add_mutually_exclusive_group(required=True)
    source.add_argument('receipt', nargs='?', type=_path)
    source.add_argument('--inclusion', type=_path)
    verify.add_argument('--offline', action='store_true', help='Accepted explicitly; verification is always offline')
    verify.add_argument('--policy', choices=['anchored', 'integrity-only', 'provider-pow'],
                        help='Default: provider-pow with --online or --evidence, anchored with --chain-cache, '
                             'otherwise integrity-only')
    verify.add_argument('--online', action='store_true', help='Check timestamps against two public providers')
    verify.add_argument('--evidence', type=_path, help='Saved provider evidence to re-check offline')
    verify.add_argument('--save-evidence', type=_path, help='Write the provider evidence used to this file')
    verify.add_argument('--chain-cache', type=_path)
    verify.add_argument('--min-confirmations', type=_positive, default=6)
    verify.add_argument('--reimport', action='store_true',
                        help='Receipt files of import plans: rerun the importer on the export bytes in the file')
    verify.add_argument('--signed-label', type=_path, help='Also check this signed label (needs tallylock[sign])')
    _label_policy(verify)
    inspect = commands.add_parser('inspect', help='Bounded local presentation without verification')
    inspect.add_argument('receipt', type=_path)
    proof = commands.add_parser('proof', help='Record inclusion packages')
    create = proof.add_subparsers(dest='action', required=True).add_parser('create', parents=[common])
    create.add_argument('receipt', type=_path)
    create.add_argument('--index', type=_integer, required=True)
    create.add_argument('--out', required=True, type=_path)
    create.add_argument('--without-proofs', action='store_true')
    evidence = commands.add_parser('evidence', help='Explicit external chain evidence')
    export = evidence.add_subparsers(dest='action', required=True).add_parser('export', parents=[common])
    export.add_argument('--bitcoin-rpc', required=True, metavar='CONFIG', type=_path)
    export.add_argument('--height', type=_integer, action='append', required=True)
    export.add_argument('--out', required=True, type=_path)
    recover = commands.add_parser('recover-seal', help='Resume an explicit durable seal checkpoint')
    recover.add_argument('receipt', type=_path)
    lock = commands.add_parser('recover-lock', help='Recover only the explicitly observed abandoned lock')
    lock.add_argument('receipt', type=_path)
    lock.add_argument('--observed-sha256', required=True)
    doctor = commands.add_parser('doctor', help='Read-only installation and receipt diagnostics')
    doctor.add_argument('receipt', nargs='?', type=_path)
    run = commands.add_parser('run', help='Run your command once and record the attempt: tallylock run -- CMD')
    run.add_argument('--outputs', type=_path)
    run.add_argument('--score-file', type=_path)
    run.add_argument('--config', type=_path, action='append', default=[])
    run.add_argument('--max-attempts', type=_positive, default=100,
                     help='How many runs the plan allows (100). Give the number of --repeat, and a receipt shows that no run is missing')
    run.add_argument('--new-record', action='store_true',
                     help='Start a new record for the same code and command. The old one stays, and later runs go to the new one')
    run.add_argument('--no-anchor', action='store_true')
    run.add_argument('--repeat', type=_positive, default=1)
    run.add_argument('--setup', type=_path)
    run.add_argument('--dataset', type=_path)
    run.add_argument('--no-tsa', action='store_true')
    run.add_argument('--tsa', action='append', default=[])
    run.add_argument('--wait', type=_seconds, metavar='SECONDS')
    run.add_argument('--lock', type=_path)
    run.add_argument('--import', dest='import_spec', metavar='PROFILE:PATH[,PATH2]')
    run.add_argument('--check', action='store_true')
    run.add_argument('argv', nargs=argparse.REMAINDER)
    run.set_defaults(options=run._option_string_actions)
    importer = commands.add_parser('import', help='Record one attempt from an existing export of a trace or eval tool')
    importer.add_argument('profile', choices=PROFILES)
    importer.add_argument('paths', metavar='PATH[,PATH2]')
    importer.add_argument('--lock', required=True, type=_path)
    importer.add_argument('--check', action='store_true')
    importer.add_argument('--max-attempts', type=_positive, default=100)
    importer.add_argument('--new-record', action='store_true')
    importer.add_argument('--no-anchor', action='store_true')
    importer.add_argument('--no-tsa', action='store_true')
    importer.add_argument('--tsa', action='append', default=[])
    importer.add_argument('--wait', type=_seconds, metavar='SECONDS')
    score = commands.add_parser('score', help='Show the real score and claim line for a plan')
    score.add_argument('plan_id', nargs='?')
    score.add_argument('--plan')
    score.add_argument('--all', action='store_true', help='List every plan of this repository with its command and its score')
    score.add_argument('--online', action='store_true', help='Check Bitcoin proofs of ledger heads against two public providers')
    check = commands.add_parser('check', help='Check a pasted claim line against this repository')
    check.add_argument('claim')
    check.add_argument('--online', action='store_true', help='Check Bitcoin proofs of ledger heads against two public providers')
    refresh = commands.add_parser('refresh', help='Recover, re-stamp and upgrade ledger timestamps')
    refresh.add_argument('--plan')
    refresh.add_argument('--tsa', action='append', default=[])
    refresh.add_argument('--wait', type=_seconds, metavar='SECONDS')
    export = commands.add_parser('export', help='Copy one plan into a bundle, or write an in-toto statement or receipt file')
    export.add_argument('plan')
    export.add_argument('--out', type=_path)
    export.add_argument('--format', choices=['bundle', 'intoto', 'receipt'], default='bundle')
    export.add_argument('--label-title')
    export.add_argument('--label-submitted-by')
    export.add_argument('--label-link', action='append', default=[])
    export.add_argument('--with-outputs', action='store_true')
    registry = commands.add_parser('registry', help='Add plans to a registry folder and re-verify it')
    registry_actions = registry.add_subparsers(dest='action', required=True)
    registry_add = registry_actions.add_parser('add', parents=[common])
    registry_add.add_argument('registry', type=_path)
    registry_add.add_argument('source', type=_path)
    registry_add.add_argument('plan')
    registry_add.add_argument('--title', required=True)
    registry_add.add_argument('--trust', required=True, choices=['anchored', 'signed', 'declared'])
    registry_add.add_argument('--submitted-by', required=True)
    registry_verify = registry_actions.add_parser('verify', parents=[common])
    registry_verify.add_argument('registry', type=_path)
    registry_migrate = registry_actions.add_parser('migrate', parents=[common])
    registry_migrate.add_argument('registry', type=_path)
    registry_migrate.add_argument('--dry-run', action='store_true')
    board = commands.add_parser('board', help='Build the static Receipts Board from a registry')
    board.add_argument('registry', type=_path)
    board.add_argument('--out', required=True, type=_path)
    compare = commands.add_parser('compare', help='Compare two plans: same setup, and is the gap just noise?')
    compare.add_argument('left', metavar='OLD')
    compare.add_argument('right', metavar='NEW')
    compare.add_argument('--claims', action='store_true',
                         help='Compare the pass rate, cost and intervention claims of two receipt files or plans')
    compare.add_argument('--rule', choices=['noise', 'exact'])
    compare.add_argument('--min-detectable')
    adapters = commands.add_parser('adapters', help="Read another tool's records")
    adapter_import = adapters.add_subparsers(dest='action', required=True).add_parser('import', parents=[common])
    adapter_import.add_argument('kind', choices=['inspect', 'proofbundle'])
    adapter_import.add_argument('path', type=_path)
    locks = commands.add_parser('lock', help='Write a lock for imports: the regression set and the rules')
    lock_new = locks.add_subparsers(dest='action', required=True).add_parser('new', parents=[common])
    lock_new.add_argument('--profile', required=True, choices=PROFILES)
    cases = lock_new.add_mutually_exclusive_group()
    cases.add_argument('--cases', type=_path)
    cases.add_argument('--cases-from', type=_path)
    lock_new.add_argument('--name', required=True)
    lock_new.add_argument('--pass-rule', type=_path)
    for option in ('cost', 'interventions', 'options', 'tolerance'):
        lock_new.add_argument('--' + option, type=_path)
    lock_new.add_argument('--tool-ref')
    lock_new.add_argument('--content-sha256')
    lock_new.add_argument('--out', required=True, type=_path)
    lock_new.add_argument('--replace', action='store_true')
    gate = commands.add_parser('gate', help='Release check: block when a claim is worse than the baseline release')
    gate.add_argument('candidate', type=_path)
    baseline = gate.add_mutually_exclusive_group()
    baseline.add_argument('--baseline', type=_path)
    baseline.add_argument('--releases', type=_path)
    baseline.add_argument('--no-baseline', choices=['not_requested'])
    for option in ('--candidate-commit', '--baseline-commit', '--anchor-commit'):
        gate.add_argument(option)
    gate.add_argument('--baseline-ancestor', action='store_true')
    gate.add_argument('--require-immutable-baseline', action='store_true')
    gate.add_argument('--anchor', type=_path)
    gate.add_argument('--anchor-ancestor', action='store_true')
    gate.add_argument('--store', type=_path)
    gate.add_argument('--earlier-plans', type=_path)
    gate.add_argument('--on-earlier-blocked', choices=['warn', 'block'], default='warn')
    gate.add_argument('--allow-unknown', default='')
    gate.add_argument('--on-lock-change', metavar='{block,accept,accept:DIGEST,accept:none}', default='block')
    gate.add_argument('--on-tolerance-widen', choices=['block', 'accept'], default='block')
    gate.add_argument('--max-failed-runs', type=_integer, default=0)
    gate.add_argument('--on-identical', choices=['note', 'warn', 'block'])
    gate.add_argument('--on-no-baseline', choices=['block', 'first-only', 'pass'], default='first-only')
    gate.add_argument('--no-require-timestamp', action='store_true')
    gate.add_argument('--allow-dirty', action='store_true')
    gate.add_argument('--record-only', action='store_true')
    gate.add_argument('--context', type=_path)
    gate.add_argument('--summary-md', type=_path)
    gate.add_argument('--name', default='release')
    gate.add_argument('--rule', choices=['noise', 'exact'], default='noise')
    gate.add_argument('--min-detectable')
    gate.add_argument('--on-unclear', choices=['warn', 'block'])
    gate.add_argument('--score-direction', choices=['higher', 'lower'])
    gate.add_argument('--score-tolerance')
    gate.add_argument('--on-command-change', choices=['block', 'accept'])
    gate.add_argument('--on-dataset-unknown', choices=['warn', 'block'])
    gate.add_argument('--comment-md', type=_path)
    gate.add_argument('--earlier-verdicts', type=_path)
    merge = commands.add_parser('merge-ledger', help='Merge ledger plans append-only into a ledger store or work tree')
    merge.add_argument('--from', dest='source', required=True, type=_path)
    merge.add_argument('--into', required=True, type=_path)
    merge.add_argument('--check', action='store_true')
    merge.add_argument('--redact', action='store_true')
    label = commands.add_parser('label', help='Sign a receipt file, or check a signed label (needs tallylock[sign])')
    label_actions = label.add_subparsers(dest='action', required=True)
    label_sign = label_actions.add_parser('sign', parents=[common])
    label_sign.add_argument('receipt', type=_path)
    label_sign.add_argument('--out', type=_path)
    label_sign.add_argument('--identity-token-file', type=_path)
    label_sign.add_argument('--git-tag')
    label_sign.add_argument('--git-tag-ref')
    label_sign.add_argument('--git-tag-object')
    label_sign.add_argument('--staging', action='store_true')
    label_sign.add_argument('--public-log-ok', action='store_true')
    label_verify = label_actions.add_parser('verify', parents=[common])
    label_verify.add_argument('receipt', type=_path)
    label_verify.add_argument('signed_label', metavar='label', type=_path)
    _label_policy(label_verify)
    share = commands.add_parser('share', help='Print a link and badge that open a receipt file in the browser verifier')
    share.add_argument('receipt', type=_path)
    share.add_argument('--baseline', type=_path)
    share.add_argument('--github')
    share.add_argument('--commit')
    share.add_argument('--path')
    share.add_argument('--badge')
    demo = commands.add_parser('demo', help='See it work: a toy eval, its real score, and a gate that stops a worse version')
    demo.add_argument('--keep', metavar='DIR', type=_path)
    commands.add_parser('capabilities', help='Print every command as machine-readable JSON')
    commands.add_parser('agent-guide', help='Print the guide for AI assistants')
    return parser


def _label_policy(parser):
    # 3.1: exactly one policy; checked in _label_args, where the error is exit 2.
    parser.add_argument('--identity')
    parser.add_argument('--issuer')
    parser.add_argument('--github', metavar='OWNER/REPO')
    parser.add_argument('--workflow')
    parser.add_argument('--trigger', action='append')
    parser.add_argument('--repository-id')
    parser.add_argument('--allow-commit-unverified', action='store_true')
    parser.add_argument('--allow-declared-tag', action='store_true')
    parser.add_argument('--any-identity', action='store_true')
    parser.add_argument('--trusted-root', type=_path)
    parser.add_argument('--tuf', action='store_true')
    parser.add_argument('--staging', action='store_true')


_LABEL_OPTIONS = ('identity', 'issuer', 'github', 'workflow', 'trigger', 'repository_id', 'allow_commit_unverified',
                  'allow_declared_tag', 'any_identity', 'trusted_root', 'tuf', 'staging')


def _label_args(args):
    """The policy and trust root of 3.1 and V-4; argument errors are exit 2."""
    from . import label
    chosen = [name for name, given in (('identity', args.identity is not None or args.issuer is not None),
                                       ('github', args.github is not None), ('any', args.any_identity)) if given]
    if len(chosen) != 1:
        raise _Shown("Give exactly one policy: --identity ID --issuer ISSUER, --github OWNER/REPO, or --any-identity",
                     code=2)
    mode = chosen[0]
    github_only = [args.workflow is not None, args.trigger is not None, args.repository_id is not None,
                   args.allow_commit_unverified, args.allow_declared_tag]
    if mode != 'github' and any(github_only):
        raise _Shown("--workflow, --trigger, --repository-id, --allow-commit-unverified and --allow-declared-tag go "
                     "with --github", code=2)
    policy = label.Policy(mode, identity=args.identity, issuer=args.issuer, repository=args.github,
                          workflow=args.workflow, triggers=tuple(args.trigger or ('push',)),
                          repository_id=args.repository_id, allow_commit_unverified=args.allow_commit_unverified,
                          allow_declared_tag=args.allow_declared_tag)
    problem = label.policy_problem(policy)
    if problem is not None:
        raise _Shown(problem, code=2)
    if args.trusted_root is not None and args.tuf:
        raise _Shown("Choose --trusted-root or --tuf, not both", code=2)
    if args.staging and args.trusted_root is None and not args.tuf:
        raise _Shown("--staging needs --trusted-root FILE or --tuf: no staging root is bundled", code=2)
    return policy


def _label_root(args):
    from . import label
    if args.trusted_root is not None:
        return label.file_root(args.trusted_root)
    if args.tuf:
        return _tuf_root(args.staging)
    return label.bundled_root()


def _tuf_root(staging):
    """V-4 --tuf: the current root through Sigstore's TUF repository; the only network use of label verify."""
    from . import label
    if not label.extra_installed():
        return label.Root(b'', 'tuf', 'not fetched')
    try:
        _, data = label.Services().trust_config(staging)
    except Exception:
        raise _Shown("The trust root could not be fetched through Sigstore's TUF repository", code=5) from None
    from datetime import datetime, timezone
    moment = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    return label.Root(data, 'tuf', f"fetched through Sigstore's TUF repository at {moment}")


def _label_verify(args, phase):
    from . import label
    policy = _label_args(args)
    from . import receipt
    receipt_data = receipt._read(_path(args.receipt))
    label_data = label.read_file(_path(args.signed_label))
    phase[0] = 'local'
    return label.verify(receipt_data, label_data, policy, _label_root(args))


def _label_sign(args, phase):
    from . import label
    if args.git_tag is not None and (args.git_tag_ref is not None or args.git_tag_object is not None):
        raise _Shown("Choose --git-tag REF, or --git-tag-ref REF with --git-tag-object SHA", code=2)
    if (args.git_tag_ref is None) != (args.git_tag_object is None):
        raise _Shown("--git-tag-ref and --git-tag-object go together", code=2)
    options = label.SignOptions(out=args.out, token_file=args.identity_token_file, git_tag=args.git_tag,
                                git_tag_ref=args.git_tag_ref, git_tag_object=args.git_tag_object,
                                staging=args.staging, public_log_ok=args.public_log_ok)
    phase[0] = 'local'
    return label.sign(_path(args.receipt), options)


def _recognized(argv):
    if argv and argv[0] in COMMANDS:
        return argv[0]
    if len(argv) >= 2 and (argv[0], argv[1]) in {('proof', 'create'), ('evidence', 'export'), ('registry', 'add'),
                                                  ('registry', 'verify'), ('registry', 'migrate'),
                                                  ('adapters', 'import'), ('lock', 'new'),
                                                  ('label', 'sign'), ('label', 'verify')}:
        return '.'.join(argv[:2])
    return None


def _report(command):
    return {'format': 'prove.command.v1', 'command': command, 'code': 0,
            'registration_id': None, 'receipt_id': None, 'local_state': None, 'output': None,
            'anchor_action': {'state': 'not_requested', 'report': None}, 'data': None,
            'errors': [], 'limitations': list(LIMITATIONS)}


def _path(value):
    # Do not resolve symlinks. The parent is the selected trusted opened root;
    # its final component is always traversed through no-follow primitives.
    return Path(value).absolute()


def _read(value, limit=8_388_608):
    from .filesystem import Directory
    selected = _path(value)
    with Directory(selected.parent) as parent:
        return parent.read(selected.name, limit=limit)


def _json_file(value):
    from . import canonical
    return canonical.loads(_read(value))


@contextmanager
def _receipt(value, *, create=False):
    from .filesystem import Directory
    selected = _path(value)
    with Directory(selected.parent) as parent:
        from .paths import validate_path
        validate_path(selected.name)
        if create:
            try:
                os.stat(selected.name, dir_fd=parent.fd, follow_symlinks=False)
            except FileNotFoundError:
                # A single final component: mkdir_exclusive cannot create ancestors.
                parent.mkdir_exclusive(selected.name)
        # The selected root remains open across every backend phase.
        with Directory(Path(selected.name), dir_fd=parent.fd) as directory:
            previous = os.open('.', os.O_RDONLY | os.O_DIRECTORY)
            primary_error = False
            try:
                _check_selected(directory, selected)
                # Backend APIs take Paths. A descriptor-selected cwd preserves the
                # actual selected inode even if its external name is replaced.
                # All CLI path arguments were made absolute before this scope.
                os.fchdir(directory.fd)
                yield directory, Path('.')
                _check_selected(directory, selected)
            except BaseException:
                primary_error = True
                raise
            finally:
                cleanup_error = None
                try:
                    os.fchdir(previous)
                except OSError as error:
                    cleanup_error = error
                try:
                    os.close(previous)
                except OSError as error:
                    if cleanup_error is None:
                        cleanup_error = error
                if cleanup_error is not None and not primary_error:
                    raise cleanup_error


def _check_selected(directory, selected):
    from .filesystem import Directory, _same
    try:
        with Directory(selected) as visible:
            if not _same(os.fstat(directory.fd), os.fstat(visible.fd)):
                raise TallyLockError('Selected receipt identity changed', code=5)
    except TallyLockError:
        raise TallyLockError('Selected receipt identity could not be preserved', code=5) from None


def _outside(directory, parent):
    from .filesystem import _contains_directory
    from .store import _ancestor
    if _ancestor(directory, parent) or _contains_directory(directory.fd, os.fstat(parent.fd)):
        raise TallyLockError('Output must be outside the operated receipt')


def _write(value, data, *, receipt=None, selected_receipt=None, over=None):
    """over: what the file holds that this one takes the place of."""
    from .filesystem import Directory
    selected = _path(value)

    def as_it_was():
        try:
            same = parent.read(selected.name, len(over)) == over
        except (TallyLockError, OSError):
            same = False
        if not same:
            raise TallyLockError(f"{named(selected.name)} changed in the meantime, so TallyLock did not write over it. Look at it, and run the command again.", code=5)
    with Directory(selected.parent) as parent:
        if receipt is not None:
            _check_selected(receipt, selected_receipt)
            _outside(receipt, parent)
        parent.atomic_write(selected.name, data, *([] if over is None else [True, as_it_was]))
        if receipt is not None:
            _check_selected(receipt, selected_receipt)


def _ids(report, directory, *, result=True):
    from . import canonical
    from .store import _manifest, _optional_read, _canonical_object
    from .schema import validate_result
    manifest = _manifest(directory)
    report['registration_id'] = canonical.digest(manifest)
    if result:
        data = _optional_read(directory, 'result.json')
        if data is not None:
            core = _canonical_object(data, 'result')
            validate_result(core, manifest)
            report['receipt_id'] = canonical.digest(core)


def _inspect(directory):
    from . import anchors, canonical, schema
    from .store import _root, _manifest, _optional_read, _canonical_object
    names = _root(directory)
    manifest = _manifest(directory)
    result = None
    if 'result.json' in names:
        result = _canonical_object(directory.read('result.json'), 'result')
        schema.validate_result(result, manifest)
    inventory = {} if result is None else result['inventory']
    selected = sorted(inventory, key=lambda path: path.encode('utf-8'))[:100]
    proofs = {}
    for target, core in (('manifest', manifest), ('result', result)):
        info = None
        if core is None:
            state = 'core_missing'
        elif 'proofs' not in names:
            state = 'missing'
        else:
            data = _optional_read(directory, f'proofs/{target}.ots', limit=anchors.MAX_PROOF_BYTES)
            if data is None:
                state = 'missing'
            else:
                info = anchors.inspect(data, canonical.digest(core))
                state = ('attestation_present' if info['bitcoin_heights'] else
                         'pending' if info['pending_count'] else 'unsupported')
        proofs[target] = {'state': state, 'inspection': info}
    return {'format': 'prove.inspection.v1', 'code': 0, 'verification': 'not_performed',
            'registration_id': canonical.digest(manifest),
            'receipt_id': None if result is None else canonical.digest(result),
            'local_state': 'registered' if result is None else 'sealed',
            'name': manifest['name'], 'profile': manifest['profile'],
            'attempt_id': None if result is None else result['attempt_id'],
            'outcome': None if result is None else result['outcome'],
            'inventory_count': len(inventory),
            'inventory_preview': [{'path': path, 'sha256': inventory[path]['sha256'],
                                   'bytes': inventory[path]['bytes']} for path in selected],
            'preview_truncated': len(inventory) > 100, 'proofs': proofs,
            'limitations': list(LIMITATIONS)}


def _dispatch(args, report, phase):
    from . import canonical
    command = report['command']
    if command == 'init':
        from .schema import default_manifest
        report['output'] = str(_path(args.out))
        value = default_manifest(args.name)
        phase[0] = 'output'
        _write(args.out, canonical.dumps(value))
        report['local_state'] = 'initialized'
        return report
    if command == 'pre-register':
        from . import schema, store
        if args.anchor:
            from . import timestamping
        report['output'] = str(_path(args.receipt))
        manifest = _json_file(args.manifest)
        schema.validate_manifest(manifest)
        phase[0] = 'local'
        with _receipt(args.receipt, create=True) as (directory, pinned):
            report['registration_id'] = store.register(manifest, pinned)
            report['local_state'] = 'registered'
            _check_selected(directory, args.receipt)
            if args.anchor:
                _anchor(pinned, ('manifest',), 'submit', report, phase)
        return report
    if command == 'label.sign':
        return _label_sign(args, phase)
    if command == 'label.verify':
        return _label_verify(args, phase)
    if command == 'verify':
        from . import verify
        there = args.receipt is None or os.path.exists(args.receipt)
        if not there and re.fullmatch('[0-9a-f]{4,64}', args.receipt.name):
            raise _Shown('verify reads a receipt file, and this looks like a plan ID. Make the file first: tallylock export '
                         'PLAN_ID --format receipt --out receipt.json', code=2)
        getattr(args, 'render_context', {}).update(there=there, link=args.receipt is not None and os.path.islink(args.receipt))
        if args.receipt is not None and _regular_file(args.receipt):
            return _verify_receipt_file(args, phase)
        if args.signed_label is not None or _label_given(args):
            raise _Shown("--signed-label and its policy options apply to receipt files", code=2)
        if args.reimport:
            raise _Shown("--reimport applies to receipt files, not receipt folders", code=2)
        if args.online and args.offline:
            raise _Shown("Choose --online or --offline, not both", code=2)
        policy = args.policy or ('provider-pow' if args.online or args.evidence else
                                 'anchored' if args.chain_cache else 'integrity-only')
        cache = None
        if policy == 'anchored' and args.chain_cache:
            cache = _json_file(args.chain_cache)
        options = {'policy': policy, 'chain_cache': cache, 'minimum_confirmations': args.min_confirmations}
        if policy == 'provider-pow':
            options['provider_evidence'] = _json_file(args.evidence) if args.evidence else None
        phase[0] = 'local'
        if args.inclusion:
            checked = verify.inclusion(_json_file(args.inclusion), **options)
        else:
            # Verifier owns opening/validating its receipt so all invoked failures
            # retain the exact Verification.report rather than a CLI envelope.
            checked = verify.full(_path(args.receipt), **options)
        result = checked.report
        if args.save_evidence and checked.evidence is not None:
            phase[0] = 'output'
            _write(args.save_evidence, canonical.dumps(checked.evidence))
        if args.policy is None and result.get('format') == 'prove.verification.v1':
            result['effective_policy'] = policy
            result['timestamp_checked'] = policy in ('anchored', 'provider-pow')
        return result
    if command == 'doctor':
        from . import doctor
        checks = doctor.install_checks()
        if args.receipt is not None:
            phase[0] = 'local'
            try:
                with _receipt(args.receipt) as (directory, pinned):
                    inspection = _inspect(directory)
            except (TallyLockError, OSError):
                checks.append(doctor.unreadable(args.receipt))
            else:
                states = {target: value['state'] for target, value in inspection['proofs'].items()}
                checks.append(doctor.timestamp_check(args.receipt, states, inspection['receipt_id'] is not None))
        return doctor.report(checks)
    if command == 'compare' and args.claims:
        return _claims_compare(args, phase)
    if command == 'compare' and any(value.endswith('.json') or _regular_file(value) and not re.fullmatch('[0-9a-f]+', value)
                                    for value in (args.left, args.right)):
        raise _Shown('compare reads plan IDs, and this is a file. To compare two receipt files, run: tallylock gate NEW.json '
                     '--baseline OLD.json (for plain scores add --score-direction higher or lower). If both have a lock, '
                     'there is also: tallylock compare OLD.json NEW.json --claims', code=2)
    if command == 'compare' and (args.rule is not None or args.min_detectable is not None):
        raise _Shown('--rule and --min-detectable go with --claims', code=2)
    if command == 'gate':
        return _gate(args, phase)
    if command == 'merge-ledger':
        return _merge_ledger(args, phase)
    if command in ('run', 'score', 'check', 'refresh', 'export', 'compare', 'import'):
        return _tally_command(command, args, phase)
    if command in ('registry.add', 'registry.verify', 'registry.migrate', 'board', 'adapters.import', 'capabilities',
                   'agent-guide', 'lock.new', 'share', 'demo'):
        return _hub_command(command, args, phase)
    if command == 'evidence.export':
        from . import evidence
        report['output'] = str(_path(args.out))
        phase[0] = 'local'
        value = evidence.export(_path(args.bitcoin_rpc), args.height)
        phase[0] = 'output'
        _write(args.out, canonical.dumps(value))
        report['data'] = {'tip': value['tip'], 'heights': sorted(int(h) for h in value['blocks']),
                          'trust': 'external_explicit', 'freshness': 'cached_only'}
        return report
    # Parse all seal data before any local writes. Paths and JSON are data only.
    # Trusted code and dependencies load before entering a data-controlled cwd.
    from . import anchors, schema, store
    if command in ('anchor', 'upgrade') or (command == 'seal' and args.anchor):
        from . import timestamping
    if command == 'proof.create':
        from .verify import make_inclusion
    options = {}
    if command == 'seal':
        from . import records
        options = {'attempt_id': args.attempt, 'outcome': args.outcome, 'reason': args.reason,
                   'score_path': args.score_path}
        options['events'] = None if args.events is None else records.decode(_read(args.events, 64 * 1024 * 1024), require_canonical=False)
        for name in ('roles', 'media_types', 'aggregate', 'metadata'):
            selected = getattr(args, name)
            options[name] = None if selected is None else _json_file(selected)
    phase[0] = 'local'
    with _receipt(args.receipt) as (directory, pinned):
        if command == 'inspect':
            return _inspect(directory)
        if command == 'seal' or command == 'recover-seal':
            from . import store
            value = (store.seal(pinned, None if args.artifacts is None else _path(args.artifacts), **options)
                     if command == 'seal' else store.recover_seal(pinned))
            report['registration_id'] = value['registration_id']
            report['receipt_id'] = canonical.digest(value)
            report['local_state'] = 'sealed'
            _check_selected(directory, args.receipt)
            if command == 'seal' and args.anchor:
                _anchor(pinned, ('manifest', 'result'), 'submit', report, phase)
        elif command in ('anchor', 'upgrade'):
            _ids(report, directory)
            report['local_state'] = 'sealed' if report['receipt_id'] is not None else 'registered'
            # A registered receipt has no result yet, so 'all' means the manifest alone.
            if args.target == 'result' and report['receipt_id'] is None:
                raise _Shown('This receipt has no sealed result yet. Seal it first, or use --target manifest.', code=3)
            if args.target == 'all':
                targets = ('manifest', 'result') if report['receipt_id'] is not None else ('manifest',)
            else:
                targets = (args.target,)
            _anchor(pinned, targets, 'submit' if command == 'anchor' else 'upgrade', report, phase)
        elif command == 'recover-lock':
            from .filesystem import recover_lock
            recover_lock(directory, args.observed_sha256)
            report['local_state'] = 'lock_recovered'
            # Lock recovery says nothing about whether a seal completed.
        elif command == 'proof.create':
            report['output'] = str(_path(args.out))
            value = make_inclusion(pinned, args.index, include_proofs=not args.without_proofs)
            report['registration_id'] = value['registration_id']
            report['receipt_id'] = value['receipt_id']
            phase[0] = 'output'
            _write(args.out, canonical.dumps(value), receipt=directory, selected_receipt=args.receipt)
            report['data'] = {'index': value['index'], 'size': value['size']}
    return report


def _regular_file(value):
    import stat
    try:
        return stat.S_ISREG(os.stat(_path(value), follow_symlinks=False).st_mode)
    except OSError:
        return False


def _label_given(args):
    return any(getattr(args, name) not in (None, False) for name in _LABEL_OPTIONS)


def _verify_receipt_file(args, phase):
    from . import label, receipt
    if args.policy or args.evidence or args.save_evidence:
        raise _Shown("--policy, --evidence and --save-evidence apply to receipt folders, not receipt files", code=2)
    if args.online and (args.offline or args.chain_cache):
        raise _Shown("Choose --online, --offline or --chain-cache, not two of them", code=2)
    policy = None
    if args.signed_label is not None:
        policy = _label_args(args)
    elif _label_given(args):
        raise _Shown("The signed-label policy options need --signed-label LABEL", code=2)
    cache = _json_file(args.chain_cache) if args.chain_cache else None
    phase[0] = 'local'
    path = _path(args.receipt)
    data = receipt._read(path)
    report, state = receipt.verify_state(data, check_proofs=True, chain_cache=cache, online=args.online,
                                         minimum_confirmations=args.min_confirmations, reimport_exports=args.reimport)
    if state is not None and args.human_mode:
        getattr(args, 'render_context', {})['figures'] = receipt.figures(state)
    if report['integrity'] == 'broken' and not receipt.recognized(data):
        getattr(args, 'render_context', {})['foreign'] = True
    if policy is None:
        # V-7: a label next to the file is named, never checked, and never changes the exit code.
        name = label.label_name(path.name)
        if name is not None and os.path.lexists(path.with_name(name)):
            report['signed_label_file'] = name
        return report
    # V-6 and V-6a: the label's result joins the report; it decides the code only when the receipt's is 0.
    result = label.verify(data, label.read_file(_path(args.signed_label)), policy, _label_root(args))
    report['signed_label'] = {key: value for key, value in result.items() if key != 'format'}
    if report['code'] == 0:
        report['code'] = result['code']
    return report


def _anchor(receipt, targets, action, report, phase):
    from . import timestamping
    phase[0] = 'anchor'
    report['anchor_action'] = {'state': 'failed', 'report': None}
    value = getattr(timestamping, action)(receipt, targets=targets)
    report['anchor_action'] = {'state': 'returned', 'report': value}
    phase[0] = 'local'


def _repo():
    import subprocess
    try:
        top = subprocess.run(['git', 'rev-parse', '--show-toplevel'], capture_output=True, timeout=30)
    except OSError:
        raise TallyLockError("git is required for run, score and check", code=2) from None
    if top.returncode:
        if b'xcrun:' in top.stderr or b'xcode-select:' in top.stderr:
            # macOS has a /usr/bin/git that only asks for the developer tools until they are installed.
            raise TallyLockError("git is not installed yet. Run: xcode-select --install", code=2)
        raise TallyLockError("Run this inside a git repository", code=2)
    return Path(top.stdout.decode().strip())


class _Shown(TallyLockError):
    # Messages written by the run/score/check commands themselves; safe to show as-is.
    pass


def _tally_command(command, args, phase):
    try:
        return _tally(command, args, phase)
    except (_Shown, Exists):
        raise
    except TallyLockError as error:
        raise _Shown(error.message, code=error.code) from None


def _from_top(repo, argv, results=()):
    """The command starts in the top folder of the repository, wherever the user stands. A script that is only here would not
    be found there, and the failed run would stay on record."""
    here = os.getcwd()
    if os.path.samefile(here, repo):
        return
    folder = os.path.relpath(here, os.path.realpath(repo))
    found, elsewhere = False, []  # found: the script, which is the first file in the command, is where the command looks.
    for place, word in enumerate(argv):
        # isfile and lexists are False for what cannot be a path, such as a long piece of code.
        if os.path.isabs(word) or os.path.lexists(os.path.join(repo, word)):
            found = found or os.path.isfile(os.path.join(repo, word)) and not (place == 0 and os.path.isabs(word))
        elif os.path.isfile(word):
            # A word without an ending can be a name, as in make eval.
            a_file = os.path.splitext(word)[1] or os.access(word, os.X_OK)
            if place == 0 or a_file and not (found or elsewhere or argv[place - 1].startswith('--')):
                quoted = folder if re.fullmatch(r'[\w./-]+', folder) else f'"{folder}"'
                own = (f", or, if your eval must run in its own folder, tallylock run -- sh -c 'cd {quoted} && YOUR COMMAND'"
                       if re.fullmatch(r'[\w ./-]+', folder) else '')
                raise TallyLockError(f"{named(word)} is in {named(folder)}, but TallyLock starts your command in the top folder of "
                                     f"the repository. Write {named(os.path.normpath(os.path.join(folder, word)))}{own}", code=2)
            elsewhere.append(word)
    text = f"tallylock: note: your command starts in the top folder of the repository, not in {named(folder)}."
    if elsewhere:
        text += f" {named(elsewhere[0])} is only in {named(folder)}."
    if results:
        text += f" The results are looked for at {named(os.path.relpath(results[0], os.path.realpath(repo)))} there."
    _warn(text + '\n')


def _typed(args, ours):
    """Options of ours as a person types them, whether it is one, and their names in a sentence."""
    example = {'--repeat': '5', '--max-attempts': '100', '--outputs': 'FOLDER', '--import': 'PROFILE:RESULTS', '--tsa': 'URL',
               '--wait': '10'}
    first = ' '.join(name if args.options[name].nargs == 0 else f"{name} {example.get(name, 'FILE')}" for name in ours)
    return first, len(ours) == 1, f"{', '.join(ours[:-1])} and {ours[-1]}" if len(ours) > 1 else ours[0]


def _went_along(args, argv):
    """A failed command that got an option which few evals have and TallyLock does. The command may well know it."""
    ours = [name for name in ('--repeat', '--max-attempts', '--score-file', '--no-anchor', '--no-tsa')
            if any(word.partition('=')[0] == name for word in argv)]
    if not ours:
        return None
    first, one, names = _typed(args, ours)
    return (f"tallylock: note: {names} went to your command, because {'it stands' if one else 'they stand'} behind the --. If you meant "
            f"{'the option' if one else 'the options'} of TallyLock: tallylock run {first} -- COMMAND\n")


def _behind(args):
    """An option of TallyLock behind the command would go to the command, which mostly fails then, and that run would stay on
    record. The message has our own names only: any other word can be a secret."""
    words = args.argv[1:] if args.argv[:1] != ['--'] else []
    words = words[:words.index('--')] if '--' in words else words
    ours = [name for name in dict.fromkeys(word.partition('=')[0] for word in words)
            if name in args.options and name not in ('-h', '--help')]
    if not ours:
        return
    first, one, names = _typed(args, ours)
    raise TallyLockError(
        f"{names} {'stands' if one else 'stand'} after the command, so {'it' if one else 'they'} would go to your command. Put "
        f"TallyLock's options first and -- in front of the command: tallylock run {first} -- COMMAND. If {names} "
        f"{'belongs' if one else 'belong'} to your command, the -- in front of it is enough.", code=2)


def _not_locked(repo, results, lock):
    """How many cases the eval ran that the lock does not have, in the run with the most of them, and their names."""
    from . import gatewords, imports, ledger
    most = max(results, key=lambda item: item['extra_rows'])
    if rows := most['extra_rows']:
        names = gatewords.unlocked(imports.not_locked(lock, ledger.exports(repo, most)), rows, named)
        _warn(f"tallylock: warning: {rows} {'case' if rows == 1 else 'cases'} in the results {'is' if rows == 1 else 'are'} not "
              f"in the lock, so {'it does' if rows == 1 else 'they do'} not count{names}. To count {'it' if rows == 1 else 'them'}, "
              "write a new lock with tallylock lock new. A gate still compares the old cases then.\n")


def _no_result(repo, results, lock):
    """Name the cases of the lock that the runs have no result for. They count as failed, so a case that was taken out of
    the eval looks like one that broke."""
    from . import ledger
    done = [item for item in results if item['outcome'] == 'completed']
    columns = [ledger.case_results(repo, item)['verdict'] for item in done]
    missed = {case: sum(column[place] == 'missing' for column in columns) for place, case in enumerate(lock['set']['case_ids'])}
    runs = f"{len(done)} {'completed ' if len(done) < len(results) else ''}runs"

    def tell(cases, where, there='', often=lambda case: '', advice=''):
        one, more = len(cases) == 1, f' and {len(cases) - 5} more' if len(cases) > 5 else ''
        names = ', '.join(named(case) + often(case) for case in cases[:5])
        _warn(f"tallylock: warning: {len(cases)} {'case' if one else 'cases'} of the lock {'has' if one else 'have'} no result in "
              f"{where}, so {'it counts' if one else 'they count'} as failed{there}: {names}{more}.{advice}\n")

    always = [case for case, count in missed.items() if done and count == len(done)]
    sometimes = [case for case, count in missed.items() if 0 < count < len(done)]
    if always:
        tell(always, f"run {done[0]['seq']}" if len(done) == 1 else f'any of the {runs}', advice=(
            f" Did you take {'it' if len(always) == 1 else 'them'} out of the eval? Then write a new lock with tallylock lock new."))
    if len(sometimes) == 1:
        tell(sometimes, f'{missed[sometimes[0]]} of the {runs}', ' there')
    elif sometimes:
        tell(sometimes, f'some of the {runs}', ' there', lambda case: f" ({missed[case]} run{'s' if missed[case] > 1 else ''})")


def _errors(results, details):
    """What to say when a tenth of the results or more are errors. Each counts as failed, so a wrong key looks like a bad version."""
    codes = [code for item in results for code in item['error'] if code is not None]
    total = sum(verdict != 'missing' for item in results for verdict in item['verdict'])
    if not codes or total > 10 * len(codes):
        return None
    one = len(codes) == 1
    check = ('the key, the service and its limits before you look at the cases' if {'task_error', 'metric_error'} & set(codes) else
             'that your eval still writes the scores that the pass rule of the lock names')
    return (f"tallylock: warning: {len(codes)} of {total} results {'is an error' if one else 'are errors'}: the eval got no answer or no score "
            f"there. {'It counts' if one else 'They count'} as failed. Check {check}. {details} has the details.\n")


def _run_errors(repo, results, path):
    """The same for finished runs. The file at path is that of the last one; every run's own is in its receipt."""
    from . import ledger
    done = [(item, ledger.case_results(repo, item)) for item in results if item['outcome'] == 'completed']
    seen = [item for item, found in done if any(found['error'])]
    if not seen:
        return None
    return _errors([found for _, found in done], located(ledger._numbered(path, seen[-1]['seq']) if seen[-1] is results[-1] else
                                                         repo/seen[-1]['receipt']/'artifacts'/'import'/'1-export.json'))


def _first_run(repo, result, lock, path):
    """Name the cases without a result and those with an error after the first of several runs, while the others can be saved."""
    from . import ledger
    from .terminal import example
    if result['outcome'] != 'completed':
        return None
    verdicts, parts = ledger.case_results(repo, result)['verdict'], []
    for word, gave in (('missing', 'no result'), ('error', 'an error')):
        cases = [case for case, verdict in zip(lock['set']['case_ids'], verdicts) if verdict == word]
        if cases:
            names = ', '.join(example([case]) for case in cases[:3]) + (f' and {len(cases) - 3} more' if len(cases) > 3 else '')
            of = '' if parts else f" case{'' if len(cases) == 1 else 's'} of the lock"
            parts.append(f"{gave} for {len(cases)}{of} ({names})")
    if not parts:
        return None
    alone = sum(verdict in ('missing', 'error') for verdict in verdicts) == 1
    return (f"tallylock: warning: Run {result['seq']} gave {' and '.join(parts)}. {'It counts' if alone else 'They count'} as failed.\n"
            + (_run_errors(repo, [result], path) or ''))


def _before_commit(repo, lock, path, data, how='is'):
    """Results that were kept from an older version look like results of this one once they are recorded for its commit."""
    from datetime import datetime, timezone
    from . import imports, ledger
    try:
        committed = datetime.fromtimestamp(int(ledger._git(repo, ['log', '-1', '--no-show-signature', '--format=%ct', 'HEAD'])), timezone.utc)
        what, when = 'this eval started', imports.started(lock, data)
        if when is None:
            what, when = f'{named(path.name)} was last changed', datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)
    except (OSError, OverflowError, ValueError, TallyLockError):
        return
    if when < committed:
        shown = '%Y-%m-%d %H:%M' if when.replace(second=0, microsecond=0) < committed.replace(second=0) else '%Y-%m-%d %H:%M:%S'
        _warn(f"tallylock: note: {what} on {when:{shown}} UTC, before the commit that it {how} recorded for ({committed:{shown}} UTC). Is it "
              "of this version?\n")


def _instant(args):
    """Whether to ask the RFC 3161 services. None: as for OpenTimestamps. A service that is named is asked, --no-anchor or not."""
    return False if args.no_tsa else True if args.tsa else None


def _left(seconds):
    """How much of a time limit is left, from now on; None when there is no limit."""
    end = None if seconds is None else time.monotonic() + seconds
    return lambda: None if end is None else max(0, end - time.monotonic())


def _tally(command, args, phase):
    from . import ledger, tally
    repo = _repo()
    phase[0] = 'local'
    getattr(args, 'render_context', {})['cases'] = command == 'import' or getattr(args, 'import_spec', None) is not None
    if command == 'run':
        from . import environment, evaltool, folder, local, unseen
        _behind(args)
        argv = args.argv[1:] if args.argv[:1] == ['--'] else args.argv
        if not argv:
            raise TallyLockError("Give the command to run after --", code=2)
        if '#' in argv[1:-1]:
            _warn("tallylock: warning: your command has a # and more words behind it. If that is a comment, your shell passed it on. zsh "
                  "does that in a terminal. Press Ctrl-C, and give the command again without it.\n")
        configs = []
        for config in args.config:
            try:
                configs.append(config.resolve().relative_to(repo.resolve()))
            except ValueError:
                raise TallyLockError(f"Config file must be inside the repository: {named(config)}", code=2) from None
        importing = None
        if args.lock is not None or args.import_spec is not None:
            # R-2 and R-4: both or neither, and the profiles must agree, before any command runs.
            if args.lock is None:
                raise TallyLockError("--import needs --lock: lock the regression set before the first run", code=2)
            if args.import_spec is None:
                raise TallyLockError("A plan with a lock records import attempts: give --import PROFILE:PATH", code=2)
            if args.score_file is not None:
                raise TallyLockError("--score-file does not apply to import attempts", code=2)
            lock = _read_lock(args.lock)
            profile, paths = _import_spec(args.import_spec)
            _same_profile(lock, profile)
            _check_count(lock, paths)
            importing = ledger.ImportRequest(lock, paths, 'run')
        if args.check:
            # Build note 22: check an existing export against the plan this run would use; run nothing.
            if importing is None:
                raise TallyLockError("--check applies to import attempts: give --lock and --import", code=2)
            if any('{seed}' in str(path) for path in importing.paths):
                raise TallyLockError("--check reads one file, so give its name with the number in place of {seed}", code=2)
            return _import_check(repo, argv, importing.lock, importing.paths, args.max_attempts, configs=tuple(configs),
                                 setup=args.setup, dataset=args.dataset, run=True, new_record=args.new_record)
        _from_top(repo, argv, [*(importing.paths if importing is not None else ()), *filter(None, (args.score_file, args.outputs))])
        ledger.find_program(repo, argv)
        plan = ledger.start_plan(repo, argv, configs=tuple(configs), max_attempts=args.max_attempts,
                                 setup=args.setup, dataset=args.dataset, new_record=args.new_record,
                                 lock=None if importing is None else importing.lock)
        given = (*args.config, args.lock, args.setup, args.dataset, args.outputs, args.score_file,
                 *(importing.paths if importing is not None else ()))
        found = unseen.look(plan, [path for path in given if path is not None])
        getattr(args, 'render_context', {})['top'] = repo
        _warn(''.join(f'tallylock: warning: {line}\n' for line in [
            *(f'{located(config)} may hold secrets, and a receipt holds the SHA-256 of every --config file. A short '
              'secret can be guessed from it. Keep the setting that your eval reads in a file of its own, and give that one.'
              for config in args.config if unseen.holds_secrets(config)), *unseen.sentences(found, args.repeat, top=repo)]))
        read = environment.look(repo, argv)
        values, kept = environment.values(plan.plan_id, read), local.runs(repo, plan.plan_id, ledger._read(repo, plan.plan_id)[0])
        _say('note', environment.at_the_start(read, argv) if plan.created else folder.from_before(repo, plan.plan_id))
        _say('warning', environment.before(environment.changed(kept, values), argv))
        most, room = args.max_attempts, ledger.room(plan)
        count = min(args.repeat, room) if room > 0 else args.repeat  # With no room at all, the first run is refused.
        if count < args.repeat:
            _warn(f"tallylock: note: This record is limited to {most} run{'' if most == 1 else 's'}{f' and has {most - room}' if room < most else ''}, "
                  f"so only {count} of these {args.repeat} can run.{_all_in_one(args.repeat, most)}\n")
        stdout = None if args.human_mode else sys.stderr.buffer
        tsa = _instant(args)

        def between(reports, lasting):
            """After the first run without a score, say so before the others cost time and money. Stop where they can only fail."""
            if len(reports) == 1 and not lasting:
                from . import scorehint
                left = count - 1
                said = (scorehint.warning(reports, repo, args.score_file, argv) if importing is None else
                        _first_run(repo, reports[0], importing.lock, importing.paths[0]))
                if said is not None:
                    _warn(said + f"The other {f'{left} runs start' if left > 1 else 'run starts'} now. " + (
                        f"Ctrl-C stops {'them' if left > 1 else 'it'}; what ran stays on record.\n" if importing is None else
                        "To stop here, press Ctrl-C. The run that is under way then counts as failed, so begin again with --new-record.\n"))
            # A run that went well shows that the path, the form and the names are right. A file that is only added to fails from
            # run 2 on, and so do answers from a cache.
            grows = reports[-1]['reason'] in ('import import_duplicate_case', 'import import_bad_value')
            return lasting and (grows or not any(item['outcome'] == 'completed' for item in reports))
        results = ledger.run_attempts(plan, count, outputs=args.outputs, score_file=args.score_file,
                                      stdout=stdout, anchor=not args.no_anchor, tsa=tsa, tsas=args.tsa or None,
                                      importing=importing, dataset=args.dataset, between=between,
                                      wait=args.wait, environment=values)
        _note_pending(args, [plan.directory])
        if importing is None:
            from . import scorehint
            _warn(scorehint.warning(results, repo, args.score_file, argv))
        else:
            _not_locked(repo, results, importing.lock)
            _no_result(repo, results, importing.lock)
            _say('note', evaltool.in_record(repo, plan.plan_id))
            getattr(args, 'render_context', {})['after'] = _run_errors(repo, results, importing.paths[0])
        if any(item.get('outputs') == 'missing' for item in results):
            _warn(f"tallylock: warning: there was no folder {named(args.outputs.name)} after the run, so no output files were "
                  "stored.\n")
        if any(item['exit_code'] for item in results):
            _warn(_went_along(args, argv))
        # Like time or uv run: pass on the first failing exit code, 128 plus the signal for a killed command.
        failed = [item['exit_code'] for item in results if item['exit_code']]
        code = 0 if not failed else 128 - failed[0] if failed[0] < 0 else failed[0]
        if code == 0 and any(item['outcome'] != 'completed' for item in results):
            code = 3
        if importing is not None and any(item['outcome'] == 'completed' and item['exit_code'] == code for item in results):
            from . import scorehint
            getattr(args, 'render_context', {})['why'] = scorehint.exit_code(importing.lock['profile'], code)
        entries = ledger._read(repo, plan.plan_id)[0]
        changed = environment.changed(local.runs(repo, plan.plan_id, entries))
        getattr(args, 'render_context', {}).update(environment=environment.after(changed, argv), failed=_failed(entries))
        report = {**results[-1], 'code': code, 'unversioned': found, 'environment': [
            {**item, 'changed_after': changed.pop(item['name'], None)} for item in read] + [
                {'name': name, 'path': None, 'line': None, 'changed_after': seq} for name, seq in changed.items()]}
        if args.repeat > 1:
            keys = ('seq', 'outcome', 'reason', 'import_message', 'exit_code', 'score')
            report['repeat'] = [{key: item[key] for key in keys} for item in results]
        if len(results) < args.repeat and results[-1]['seq'] >= most:
            report['plan_full'] = {'asked': args.repeat, 'fitted': len(results), 'allows': most, 'note': (
                f"Only {len(results)} of the {args.repeat} runs that you asked for fit into this record, which is limited to {most}."
                f"{_all_in_one(args.repeat, most)}")}
        elif len(results) < args.repeat:
            # With another file the same plan goes on. The lines of a cases file are the eval's own, so with a wrong shape the
            # eval changes.
            why = results[-1]['reason']
            way, same = None, (why == 'import import_no_rows' or
                               why == 'import import_wrong_shape' and importing.lock['profile'] != 'cases-jsonl-v1')
            if why == 'import import_unreadable':
                from . import scorehint
                way, same = scorehint.place(argv, repo, importing.lock['profile'], importing.paths)
            failed = sum(item['outcome'] != 'completed' for item in ledger.verify_ledger(repo, plan.plan_id)['ledger']) if same else None
            report['stopped'] = {'after': len(results), 'of': count, 'next': way, 'failed_runs': failed}
            if not args.human_mode:
                from . import render
                _warn(f"tallylock: note: {render.stopped(report)}\n")
        return report
    if command == 'import':
        from . import evaltool
        lock = _read_lock(args.lock)
        profile, paths = args.profile, _paths(args.paths)
        _same_profile(lock, profile)
        _check_count(lock, paths)
        argv = ['tallylock', 'import', profile]
        if args.check:
            report = _import_check(repo, argv, lock, paths, args.max_attempts, new_record=args.new_record)
            getattr(args, 'render_context', {})['after'] = _errors([report['case_results'] or {'error': (), 'verdict': ()}], located(paths[0]))
            return report
        plan = ledger.start_plan(repo, argv, max_attempts=args.max_attempts, lock=lock, new_record=args.new_record)
        result = ledger.run_attempt(plan, anchor=not args.no_anchor, tsa=_instant(args),
                                    tsas=args.tsa or None, importing=ledger.ImportRequest(lock, paths, 'file'),
                                    wait=args.wait)
        _note_pending(args, [plan.directory])
        if result['outcome'] == 'completed':
            _before_commit(repo, lock, paths[0], (repo/result['receipt']/'artifacts'/'import'/'1-export.json').read_bytes())
        _not_locked(repo, [result], lock)
        _no_result(repo, [result], lock)
        _say('note', evaltool.in_record(repo, plan.plan_id))
        getattr(args, 'render_context', {})['failed'] = _failed(ledger._read(repo, plan.plan_id)[0])
        getattr(args, 'render_context', {})['after'] = _run_errors(repo, [result], paths[0])
        return {**result, 'code': 0 if result['outcome'] == 'completed' else 3}
    if command == 'score' and args.plan_id is not None:
        if args.plan is not None:
            raise TallyLockError("Give the plan once, as in: tallylock score PLAN_ID", code=2)
        args.plan = args.plan_id
    if command == 'score' and args.all:
        if args.plan or args.online:
            raise TallyLockError("--all lists every plan, so it goes without a plan ID and without --online", code=2)
        from . import folder
        report, getattr(args, 'render_context', {})['next'] = folder.listed(repo)
        return report
    if command == 'score':
        from . import failures, folder
        plans = ledger.list_plans(repo)
        if not plans and not args.plan:
            raise TallyLockError("No runs recorded yet. Start with: tallylock run -- YOUR_COMMAND", code=3)
        plan_id = _plan_id(repo, args.plan) if args.plan else folder.newest_first(repo, plans)[0]
        summary = tally.plan_summary(repo, plan_id)
        overview = tally.repo_summary(repo)
        _note_open_runs(repo)
        claim = tally.format_claim(summary, overview) if summary['attempts'] else None
        half = tally._fields(summary, overview['count'])['half'] if summary['attempts'] else None
        report = {'format': 'tallylock.score.v1', 'code': 0, 'plan': summary, 'half_display': half,
                  'plans_in_repo': overview['count'], 'claim': claim, 'aborted': ledger.aborted(repo, plan_id),
                  'records_note': tally.other_records(repo, plan_id)}
        if why := failures.in_plan(repo, plan_id):
            report['failures'] = why
        manifest = ledger.load_plan(repo, plan_id)
        report['command'] = manifest['metadata']['tallylock_plan']['argv']
        if summary['best'] is None and summary['attempts']:
            from . import scorehint
            tool = scorehint.known(report['command'], repo)
            getattr(args, 'render_context', {})['tool'] = scorehint.how(tool, repo, summary['attempts']) if tool is not None else None
        if 'lock' in manifest['metadata']['tallylock_plan']:
            from . import claims, evaltool, importrow, receipt
            entries = ledger.verify_ledger(repo, plan_id)['ledger']
            _, row, data = claims.repo_attempts(repo, plan_id, entries)
            lock = manifest['metadata']['tallylock_plan']['lock']
            report['import'] = {key: row[key] for key in ('state', 'reason', 'seq', 'field')}
            report['lock'] = importrow.committed_lock(lock)
            report['trust'] = importrow.trust(lock, row['state'] == 'consistent') + [
                receipt.plan_holds(len(entries), manifest['metadata']['tallylock_plan']['max_attempts'])]
            report['identical_case_results'] = row['identical']
            report['claim_set'] = (claims.claim_set(data, data.tail(plan_id, summary['plan_number'], overview['numbered'],
                                                                    summary['ledger_head']))
                                   if data is not None and entries else None)
            report['tool_note'] = evaltool.in_record(repo, plan_id) if data is not None else None
            if row['state'] == 'inconsistent':
                report['code'] = 2
        from . import environment, local
        changed = environment.changed(local.runs(repo, plan_id, ledger._read(repo, plan_id)[0]))
        report['environment'] = [{'name': name, 'changed_after': seq} for name, seq in changed.items()]
        getattr(args, 'render_context', {})['environment'] = environment.after(changed, report['command'])
        if args.online:
            _online(report, repo, plan_id)
        return report
    if command == 'refresh':
        plans = [_plan_id(repo, args.plan)] if args.plan else ledger.list_plans(repo)
        results = []
        for plan_id in plans:
            recovered, left = ledger.recover(repo, plan_id), _left(args.wait)
            # Nobody is asked about a record that never wanted a timestamp, unless it is named.
            asked, instant = (True, True) if args.plan else ledger.wanted_stamps(repo, plan_id)
            ledger.finish_stamps(repo, plan_id, tsas=args.tsa or None, wait=left())
            results.append({'plan_id': plan_id, 'recovered': recovered, 'asked': asked,
                            'instant': (ledger.timestamp_head(repo, plan_id, tsas=args.tsa or None, wait=left()) if instant else
                                        {'state': 'not_requested'}),
                            'upgraded': ledger.upgrade_heads(repo, plan_id, wait=left())})
        _note_pending(args, [repo/'.tallylock'/'plans'/plan_id for plan_id in plans], again=True)
        return {'format': 'tallylock.refresh.v1', 'code': 0, 'plans': results}
    if command == 'export':
        from . import registry
        if not re.fullmatch('[0-9a-f]+', args.plan):
            raise TallyLockError('export takes a plan ID, not a file. tallylock score shows the IDs', code=2)
        plan_id = _plan_id(repo, args.plan)
        registry.whole(repo, plan_id)
        labelled = args.label_title is not None or args.label_submitted_by is not None or args.label_link
        if args.with_outputs and args.format != 'receipt':
            raise TallyLockError("--with-outputs applies to --format receipt only", code=2)
        if args.format == 'receipt':
            from . import receipt, share
            label = receipt.make_label(args.label_title, args.label_submitted_by, args.label_link)
            data, info = receipt.build(repo, plan_id, label=label, with_outputs=args.with_outputs)
            out = args.out or _path(receipt.default_name(plan_id))
            phase[0] = 'output'
            _write(out, data)
            doc = json.loads(data)
            return {'format': 'tallylock.export.v1', 'code': 0, 'plan_id': plan_id, 'kind': 'receipt', 'out': str(out),
                    'bytes': info['bytes'], 'attempts_in_file': info['attempts_in_file'],
                    'max_attempts': info['max_attempts'], 'claim': info['claim'],
                    'note': share.readable(doc), 'missing_runs_note': share.missing_runs(doc),
                    'records_note': tally.other_records(repo, plan_id), 'title_note': share.untitled(doc)}
        if labelled:
            raise TallyLockError("Label options apply only to --format receipt", code=2)
        if args.out is None:
            raise TallyLockError("Give --out for a bundle or in-toto export", code=2)
        if args.format == 'intoto':
            from .adapters import intoto
            from . import canonical
            phase[0] = 'output'
            _write(args.out, canonical.dumps(intoto.to_intoto(repo, plan_id)))
        else:
            registry.export(repo, plan_id, args.out)
        return {'format': 'tallylock.export.v1', 'code': 0, 'plan_id': plan_id, 'kind': args.format,
                'out': str(args.out), 'note': 'Bundles include the full stdout and stderr of every run. '
                                              'Read them before you publish.' if args.format == 'bundle' else None}
    _note_open_runs(repo)
    if command == 'compare':
        from . import compare
        result = compare.compare((repo, _plan_id(repo, args.left)), (repo, _plan_id(repo, args.right)))
        return {**result, 'code': 0}
    text = args.claim.strip() if isinstance(args.claim, str) else args.claim
    if tally.claim_fields(text) is not None:
        verdict = tally.check_claim(repo, args.claim)
    else:
        from . import claims
        verdict = claims.check_set(repo, text)
    report = {**verdict, 'code': 0 if verdict['verdict'] == 'match' else 3}
    if verdict['verdict'] == 'match':
        # The line is true for the runs it was written for. A reader must hear of the later ones.
        report['attempts'] = len(ledger._read(repo, verdict['plan_id'])[0])
        if args.online:
            _online(report, repo, verdict['plan_id'])
    return report


def _warn(text):
    """A warning goes to stderr in every output mode; a closed stderr never changes the result."""
    if text is None or sys.stderr is None:
        return
    try:
        sys.stderr.write('\n'.join(map(printable, text.split('\n'))))
        sys.stderr.flush()
    except (OSError, ValueError):
        pass


def _failed(entries):
    return sum(entry['outcome'] != 'completed' for entry in entries)


def _say(kind, text):
    """One note or warning of its own, or nothing."""
    _warn(text and f'tallylock: {kind}: {text}\n')


def _all_in_one(repeat, most):
    """How all the runs that were asked for fit into one record that allows most of them."""
    from . import ledger
    if repeat > ledger.MAX_ATTEMPTS:
        return ''
    return f" For all {repeat} in one record, {'start a new one with --new-record' if repeat <= most else f'use --max-attempts {repeat}'}."


def _note_open_runs(repo):
    """Name every attempt that started and is not in its ledger, and records of one version that a merge brought together, so that
    no count looks complete when it is not."""
    from . import ledger, started
    for group in ledger.split_plans(repo):
        names = [plan_id[:8] for plan_id in group]
        _warn(f"tallylock: note: Records {', '.join(names[:-1])} and {names[-1]} have the same code and command. That can come from a merge "
              "of two folders. Each score covers one record, and their runs cannot be put into one. For one score over all runs, make "
              f"them again in a new record, with --new-record. Without it, new runs go to {ledger.newest(repo, group[0])[:8]}.\n")
    for plan_id in ledger.list_plans(repo):
        try:
            notice = started.notice(repo/'.tallylock'/'plans'/plan_id)
        except TallyLockError as error:
            raise _Shown(error.message, code=error.code) from None
        _warn(None if notice is None else f'tallylock: note: {notice}\n')


def _note_pending(args, directories, again=False):
    """Tell the human summary how many recorded runs still wait for a timestamp, and for which services when a plain
    refresh would not ask them all; the JSON report does not change. A service may never answer: after a refresh (again),
    and with a service of the user's own, it also names the list to delete."""
    from .ledger import _services
    from .stamps import PENDING_FILE, Pending
    waiting = {path: heads for path in directories if (heads := Pending(path).heads)}
    heads = [head for found in waiting.values() for head in found.values()]
    hosts = {host for _, services in heads for host in services}
    named, leave = sorted(hosts) if hosts - {host for _, host in _services(None)} else [], None
    if waiting and (again or named):
        first, *more = waiting
        leave = f'{PENDING_FILE} in each folder of {located(first.parent)}' if more else located(first/PENDING_FILE)
    getattr(args, 'render_context', {}).update(stamps_pending=len(heads), stamps_named=named, stamps_list=leave)


def _claims_compare(args, phase):
    """Part 4: two receipt files, or two plans of this repository built as receipt files in memory. The noise rule of
    0.3 decides unless --rule exact asks for the 0.2 rule."""
    from . import claimcompare, compare, gate, noisecompare, receipt
    sides, names, repo = [], [], None
    for value in (args.left, args.right):
        try:
            if _regular_file(value) or value.endswith('.json') or os.sep in value:
                sides.append(receipt._read(_path(value)))
                names.append(located(_path(value)))
                continue
            repo = _repo()
            plan_id = _plan_id(repo, value)
            sides.append(receipt.build(repo, plan_id, claim=False)[0])
            names.append(plan_id[:8])
        except TallyLockError as error:
            raise _Shown(error.message, code=error.code) from None
    if repo is not None:
        _note_open_runs(repo)
    phase[0] = 'local'
    getattr(args, 'render_context', {})['foreign'] = [
        side for side, data in zip(('baseline', 'candidate'), sides) if not receipt.recognized(data)]

    def told(result):
        if result['reason'] == 'not_valid':
            return {'sides': None, 'order': None}
        plans = [compare.plan_in(data) for data in sides]
        found = compare.sides(repo or _path(args.right).parent, *plans, ('Before (the baseline)', 'Now (the candidate)'),
                              f"tallylock compare {names[1]} {names[0]} --claims")
        if result['reason'] in ('different_lock', 'no_lock') and (moved := gate.new_lock(*(info.get('lock') for _, info in plans))):
            found['lock_changed'] = moved
        if result['reason'] is None:
            old, new = ((info['lock'], compare.results_in(data)) for (_, info), data in zip(plans, sides))
            found |= gate.metrics(*old, *new, plans[0][0] == plans[1][0])
        return found
    if args.rule == 'exact':
        if args.min_detectable is not None:
            raise _Shown('--min-detectable needs --rule noise', code=2)
        result = claimcompare.compare(*sides)
        states = [result[name]['state'] for name in ('pass_rate', 'cost', 'interventions') if name in result]
        return {**result, **told(result), 'code': 0 if all(state == 'not_worse' for state in states) else 3}
    result = noisecompare.compare(*sides, *([] if args.min_detectable is None else [_detectable(args.min_detectable)]))
    if result['reason'] is None:
        after = result['baseline']['runs'] if result['same_plan'] else 0  # Only the later runs of one plan are the candidate's.
        why = {'baseline': compare.failures_in(sides[0]), 'candidate': compare.failures_in(sides[1], after)}
        result |= {'failures': why} if any(why.values()) else {}
        gave = {side: noisecompare.gave([value for seq, value in compare.results_in(data).items() if seq > first],
                                        compare.plan_in(data)[1]['lock']['set']['case_count'])
                for side, data, first in zip(('baseline', 'candidate'), sides, (0, after))}
        if erred := {side: found for side, found in gave.items() if noisecompare.mostly_errors(found)}:
            result = noisecompare.without_answer(result, erred)
    states = [result[name]['state'] for name in noisecompare.CLAIMS if result[name] is not None]
    return {**result, **told(result), 'code': 0 if all(state in ('not_worse', 'unclear') for state in states) else 3}


def _detectable(text):
    """N-8a: the share of cases a check must be able to notice, over 0 and at most 1."""
    from decimal import Decimal
    from .gate import decimal
    if not decimal(text) or not 0 < Decimal(text) <= 1:
        raise _Shown("--min-detectable must be a decimal over 0 and at most 1, such as 0.10", code=2)
    return text


def _gate(args, phase):
    """0.2 step 3, Part 5: the release gate over receipt files; it reads files only."""
    from . import canonical, gate, receipt
    options = gate.Options()
    for name, words in (('candidate', 'the candidate'), ('baseline', '--baseline'), ('anchor', '--anchor')):
        value = getattr(args, name)
        if value is not None and re.fullmatch('[0-9a-f]{4,64}', value.name) and not value.exists():
            raise _Shown(f'gate reads receipt files, and {words} looks like a plan ID. Write its file with: tallylock export '
                         'PLAN_ID --format receipt. Then run: tallylock gate NEW.json --baseline OLD.json. To compare two '
                         'plan IDs without blocking anything: tallylock compare OLD NEW', code=2)
    if not gate.NAME.fullmatch(args.name):
        raise _Shown("--name must be 1 to 32 of a-z, 0-9 and -, starting with a letter or digit", code=2)
    for option in ('candidate_commit', 'baseline_commit', 'anchor_commit'):
        value = getattr(args, option)
        if value is not None and not gate.COMMIT.fullmatch(value):
            raise _Shown(f"--{option.replace('_', '-')} must be a full lowercase commit ID", code=2)
    allowed = [item for item in args.allow_unknown.split(',') if item] if args.allow_unknown else []
    if any(item not in gate.CLAIMS for item in allowed) or len(set(allowed)) != len(allowed):
        raise _Shown("--allow-unknown takes a comma list of pass_rate, cost and interventions", code=2)
    if (args.anchor is None) != (args.anchor_commit is None):
        raise _Shown("--anchor and --anchor-commit go together", code=2)
    if args.anchor is not None and args.baseline is None:
        raise _Shown("--anchor needs --baseline: the anchor is a second comparison", code=2)
    if args.earlier_plans is not None and (args.store is None or args.baseline is None):
        raise _Shown("--earlier-plans needs --store and --baseline", code=2)
    if not args.record_only and args.baseline is None and args.releases is None and args.no_baseline is None:
        raise _Shown('gate compares with the receipt of the version before: add --baseline old.json. tallylock export PLAN_ID '
                     '--format receipt --out old.json writes it. For the very first version there is nothing to compare with: '
                     'add --no-baseline not_requested', code=2)
    options.name = args.name
    options.baseline = ('file' if args.baseline is not None else 'releases' if args.releases is not None
                        else 'not_requested' if args.no_baseline else 'none')
    for option in ('candidate_commit', 'baseline_commit', 'anchor_commit', 'baseline_ancestor',
                   'require_immutable_baseline', 'anchor_ancestor', 'on_earlier_blocked',
                   'on_tolerance_widen', 'max_failed_runs', 'on_no_baseline', 'allow_dirty',
                   'record_only'):
        setattr(options, option, getattr(args, option))
    options.allow_unknown = tuple(allowed)
    options.rule = args.rule
    noise_only = {name: getattr(args, name) for name in (
        'min_detectable', 'on_unclear', 'score_direction', 'score_tolerance', 'on_command_change',
        'on_dataset_unknown') if getattr(args, name) is not None}
    if args.rule == 'exact' and (noise_only or args.comment_md is not None or args.earlier_verdicts is not None):
        raise _Shown("--min-detectable, --on-unclear, the plain score options, --comment-md and --earlier-verdicts "
                     "need --rule noise", code=2)
    if args.rule == 'exact' and args.on_identical == 'note':
        raise _Shown("--on-identical note needs --rule noise", code=2)
    options.on_identical = args.on_identical or ('warn' if args.rule == 'exact' else 'note')
    if args.score_direction is None and any(name in noise_only for name in (
            'score_tolerance', 'on_command_change', 'on_dataset_unknown')):
        raise _Shown("--score-tolerance, --on-command-change and --on-dataset-unknown need --score-direction", code=2)
    if args.min_detectable is not None:
        _detectable(args.min_detectable)
    if args.score_tolerance is not None and not gate.decimal(args.score_tolerance):
        raise _Shown("--score-tolerance must be a decimal such as 0.02", code=2)
    for name, value in noise_only.items():
        setattr(options, name, value)
    options.require_timestamp = not args.no_require_timestamp
    options.store, options.earlier_plans, options.anchor = (args.store is not None, args.earlier_plans is not None,
                                                            args.anchor is not None)

    def data(path):
        try:
            return canonical.loads(_read(path))
        except TallyLockError as error:
            raise _Shown(f"{named(path.name)} is not valid JSON: {error.message}", code=2) from None

    try:
        options.on_lock_change = gate.lock_change(args.on_lock_change)
        releases = gate.parse_releases(data(args.releases)) if args.releases is not None else None
        context = gate.parse_context(data(args.context), args.rule) if args.context is not None else None
        earlier = gate.parse_earlier(data(args.earlier_plans)) if args.earlier_plans is not None else None
        verdicts = (gate.parse_verdicts(data(args.earlier_verdicts)) if args.earlier_verdicts is not None else None)
        if args.store is not None and not args.store.is_dir():
            raise _Shown("--store must be a folder", code=2)
        files = {}
        for name in ('candidate', 'baseline', 'anchor'):
            value = getattr(args, name)
            files[name] = None if value is None else receipt._read(value)
        phase[0] = 'local'
        figures = {}
        report = gate.evaluate(files['candidate'], options, baseline=files['baseline'], releases=releases,
                               anchor=files['anchor'], store=args.store, earlier=earlier, context=context,
                               figures=figures, earlier_verdicts=verdicts)
    except _Shown:
        raise
    except TallyLockError as error:
        raise _Shown(error.message, code=error.code) from None
    getattr(args, 'render_context', {}).update(
        gate_numbers=figures, gate_files=None if args.baseline is None else (located(args.baseline), located(args.candidate)))
    if args.summary_md is not None:
        phase[0] = 'output'
        _write(args.summary_md, gate.summary(report, figures).encode('utf-8'))
    if args.comment_md is not None:
        phase[0] = 'output'
        _write(args.comment_md, gate.comment(report).encode('utf-8'))
    return report


def _merge_ledger(args, phase):
    """0.2 step 3, S-3: merge every plan of --from into --into, append only (--check writes nothing)."""
    from . import ledgerstore
    for value, flag in ((args.source, '--from'), (args.into, '--into')):
        if not value.is_dir():
            raise _Shown(f"{flag} must be a folder", code=2)
    if args.check and args.redact:
        raise _Shown("--check writes nothing, so --redact does not apply", code=2)
    phase[0] = 'local'
    try:
        return ledgerstore.merge(args.source, args.into, check=args.check, redact=args.redact)
    except ledgerstore.Conflict as error:
        return ledgerstore.conflict_report(error, check=args.check, redact=args.redact)
    except TallyLockError as error:
        raise _Shown(error.message, code=error.code) from None


def _read_lock(path):
    from .imports import lock as locks
    return locks.loads(_read(path))


def _paths(text):
    paths = [item for item in text.split(',')]
    if not 1 <= len(paths) <= 2 or not all(paths):
        raise TallyLockError("Give one export file, or two separated by a comma", code=2)
    return tuple(_path(item) for item in paths)


def _import_spec(text):
    profile, colon, rest = text.partition(':')
    if not colon or profile not in PROFILES:
        near = _nearest(profile, PROFILES) if colon else f"{profile}:PATH" if profile in PROFILES else None
        raise TallyLockError("--import takes PROFILE:PATH[,PATH2] with one of the import profiles: "
                             + ', '.join(PROFILES) + (f". Did you mean {near}?" if near else ""), code=2)
    return profile, _paths(rest)


def _same_profile(lock, profile):
    if lock['profile'] != profile:
        raise TallyLockError(f"The lock is for {lock['profile']}, not {profile}", code=2)


def _check_count(lock, paths):
    from .imports import check_files
    check_files(lock, len(paths))


def _import_check(repo, argv, lock, paths, max_attempts, configs=(), setup=None, dataset=None, run=False, new_record=False):
    """Parse and print the case results without recording anything; replay checks use the plan the real import
    would use (`import` or `run --import` with the same command, configs, setup and budget) if it exists, and the older
    records of the same key."""
    from . import canonical, imports, ledger
    _check_count(lock, paths)
    identity = ledger.plan_identity(repo, argv, configs=configs, max_attempts=max_attempts, lock=lock,
                                    setup=ledger.plan_setup(setup, dataset))
    same = [] if new_record else ledger.with_key(repo, identity['key'])
    plan_id = same[-1] if same else None
    prior = ledger.replay_priors(repo, identity['key'], plan_id, lock, [] if plan_id is None else ledger._read(repo, plan_id)[0])
    files = []
    for path in paths:
        data, problem = ledger._read_export(path)
        if problem is not None:
            return {'format': 'tallylock.import-check.v1', 'code': 2, 'reason': problem, 'message': path.name,
                    'case_results': None, 'recorded': False}
        files.append(data)
    if run:
        files[0] = imports.name_run(lock, files[0], ledger.new_run_name())
    outcome = imports.run(lock, files, prior)
    if outcome.reason is None and not run:
        _before_commit(repo, lock, paths[0], files[0], 'would be')
    return {'format': 'tallylock.import-check.v1', 'code': 0 if outcome.reason is None else 2,
            'reason': outcome.reason, 'message': outcome.message,
            'case_results': None if outcome.case_results is None else canonical.loads(outcome.case_results),
            'recorded': False}


def _online(report, repo, plan_id):
    from . import ledger
    report['timestamps'] = ledger.check_heads_online(repo, plan_id)
    if any(item['state'] in ('failed', 'too_few_confirmations') for item in report['timestamps']['heads']):
        report['code'] = 3
    # A skipped proof was never checked; it passes only when a newer head, which covers it, was checked.
    covered = False
    for item in reversed(report['timestamps']['heads']):
        covered = covered or item['state'] == 'checked'
        if item['state'] == 'skipped' and not covered:
            report['code'] = 3


def _plan_id(repo, text):
    """The record that an ID or a commit names."""
    from . import folder
    plan_id, said = folder.find(repo, text)
    _say('note', said)
    return plan_id


def _hub_command(command, args, phase):
    try:
        return _hub(command, args, phase)
    except (_Shown, Exists):
        raise
    except TallyLockError as error:
        raise _Shown(error.message, code=error.code) from None


def _hub(command, args, phase):
    phase[0] = 'local'
    if command in ('registry.verify', 'registry.migrate', 'board') and not (args.registry/'entries').is_dir():
        # A wrong folder must not pass as a registry without entries.
        raise _Shown(f"{located(args.registry)} is no registry: it has no folder named entries. Give the folder that tallylock "
                     "registry add wrote to. A new registry gets it with its first entry" if args.registry.is_dir() else f"there is no folder {located(args.registry)}", code=2)
    if command == 'registry.add':
        from . import registry
        plan_id = _plan_id(args.source, args.plan)
        entry = registry.add_entry(args.registry, args.source, plan_id,
                                   {'source': 'tallylock', 'trust': args.trust, 'title': args.title,
                                    'submitted_by': args.submitted_by})
        return {**entry, 'code': 0}
    if command == 'registry.verify':
        from . import registry
        result = registry.verify_registry(args.registry)
        failed = [item for item in result.get('entries', []) if not item.get('ok')]
        return {**result, 'code': 3 if failed or result.get('leftovers') else 0}
    if command == 'registry.migrate':
        from . import registry
        result = registry.migrate(args.registry, dry_run=args.dry_run)
        return {**result, 'code': 3 if result['kept_as_folders'] else 0}
    if command == 'share':
        from . import share
        report, picture = share.share(args.receipt, share.Source(args.github, args.commit, args.path),
                                      badge_path=args.badge, baseline=args.baseline)
        if picture is not None:
            phase[0] = 'output'
            _write(args.badge, picture)
        return report
    if command == 'board':
        from . import board
        return {**board.build(args.registry, args.out), 'code': 0}
    if command == 'adapters.import':
        from .adapters import import_inspect, verify_proofbundle
        if args.kind == 'inspect':
            records = import_inspect(args.path)
            return {'format': 'tallylock.adapter-import.v1', 'code': 0, 'kind': 'inspect', 'trust': 'declared',
                    'records': records}
        result = verify_proofbundle(args.path)
        return {'format': 'tallylock.adapter-import.v1', 'code': 0 if result['ok'] else 3, 'kind': 'proofbundle',
                'trust': result.get('trust'), 'result': result}
    if command == 'lock.new':
        return _lock_new(args, phase)
    if command == 'demo':
        from . import demo
        return demo.run(args.keep, _show if args.human_mode else lambda text: None)
    if command == 'capabilities':
        from . import capabilities
        return {**capabilities.capabilities(), 'code': 0}
    from importlib.resources import files
    return {'format': 'tallylock.agent-guide.v1', 'code': 0,
            'markdown': files('tallylock').joinpath('data/agent-guide.md').read_text(encoding='utf-8')}


def _show(text):
    sys.stdout.write(text)
    sys.stdout.flush()


def _old_lock(path):
    """The bytes of the lock that --replace writes over. A folder that cannot be opened says so itself."""
    from .filesystem import Directory
    from .imports import lock as locks
    selected = _path(path)
    with Directory(selected.parent) as parent:
        try:
            data = parent.read(selected.name)
            locks.loads(data)
        except (TallyLockError, OSError):
            raise TallyLockError(f"{named(path.name)} is not a lock that TallyLock can read, so --replace does not write over it. Give "
                                 "the new lock another name.", code=2) from None
    return data


def _lock_new(args, phase):
    from . import canonical, gatewords, imports
    from .imports import lock as locks
    old = None
    if os.path.lexists(args.out):
        if not args.replace:
            raise TallyLockError(f"{named(args.out.name)} exists already. To write over it, add --replace: that replaces a lock and no other "
                                 "file. Or give the new one another name. When it only adds cases, a gate still compares the old ones.",
                                 code=2)
        old = _old_lock(args.out)
    if args.cases is None and args.cases_from is None:
        raise TallyLockError("Give --cases FILE, a JSON array of case ID strings, or --cases-from EXPORT", code=2)

    def part(path, what):
        if path is None:
            return None
        try:
            return canonical.loads(_read(path))
        except TallyLockError as error:
            raise TallyLockError(f"The {what} file is not valid JSON: {error.message}. Write decimals as strings.",
                                 code=2) from None

    model = None
    if args.cases is not None:
        case_ids = part(args.cases, 'cases')
    else:
        model = imports.reference(args.profile, _read(args.cases_from, 64 * 1024 * 1024), part(args.options, 'options'))
        case_ids = imports.case_ids(args.profile, model)
    pass_rule = part(args.pass_rule, 'pass rule')
    if args.pass_rule is None:
        pass_rule = imports.default_pass_rule(args.profile, model)
    value = locks.build(args.profile, case_ids, args.name, pass_rule,
                        cost=part(args.cost, 'cost'), interventions=part(args.interventions, 'interventions'),
                        options=part(args.options, 'options'), tolerance=part(args.tolerance, 'tolerance'),
                        tool_ref=args.tool_ref, content_sha256=args.content_sha256)
    data = canonical.dumps(value)
    phase[0] = 'output'
    _write(args.out, data, over=old)
    digest = locks.digest(value)
    return {'format': 'tallylock.lock-new.v1', 'code': 0, 'out': str(args.out), 'profile': value['profile'],
            'lock_sha256': digest, 'lock8': digest[:8], 'case_count': value['set']['case_count'],
            'cases': None if old is None else gatewords.moved_cases(locks.loads(old), value), 'needs': locks.needs(value),
            'warnings': locks.warnings(value) + ([] if model is None else imports.advice(value, model))}


def _human_mode(argv):
    argv = argv[:argv.index('--')] if '--' in argv else argv
    flags = {'--json', '--human'} & set(argv)
    if len(flags) == 1:
        return flags == {'--human'}
    try:
        return sys.stdout.isatty()
    except (AttributeError, ValueError):
        return False


def _say_why(report):
    """Why the command failed, once more in one plain line: the report is JSON, and people pipe it into something else."""
    errors = report.get('errors') or []
    if errors:
        more = f' (and {len(errors) - 1} more)' if len(errors) > 1 else ''
        kind = '' if errors[0]['stage'] == 'interrupt' else 'error: '
        _warn(f"tallylock: {kind}{' '.join(errors[0]['message'].split())}{more}\n")


def _emit(report, human=False, context=None):
    if not human:
        _say_why(report)
    if sys.stdout is None or getattr(sys.stdout, 'closed', False):
        return 5
    try:
        if human:
            from . import render
            sys.stdout.write(render.human(report, context))
        else:
            # The same JSON value; a CI runner that shows this line in its log finds no command in it.
            text = json.dumps(report, ensure_ascii=True, separators=(',', ':')).replace('##[', '##\\u005b')
            sys.stdout.write(text + '\n')
        sys.stdout.flush()
        return report['code']
    except OSError:
        # Backend scopes (including isolated HTTP children) are already closed.
        # A terminal sink error, including ENOSPC/EIO, must never trigger a
        # second report or another failed flush at interpreter shutdown.
        try:
            target = sys.stdout.fileno()
            fd = os.open(os.devnull, os.O_WRONLY)
            if fd != target:
                try:
                    os.dup2(fd, target)
                finally:
                    os.close(fd)
            # When open reused stdout's closed descriptor, ownership already
            # belongs to the stdout stream; leave it open for its final flush.
        except (OSError, ValueError, AttributeError):
            pass
        return 5


def _diagnostic(error, stage):
    fallback = {'arguments': 'Invalid command arguments',
                'input': 'Input could not be read or validated',
                'local': 'Local operation failed',
                'anchor': 'Timestamp action failed; completed local work is retained',
                'output': 'Output could not be published'}[stage]
    if isinstance(error, _Shown) and isinstance(error.message, str):
        return error.message
    if isinstance(error, Exists):
        return error.message + ('. TallyLock never overwrites a file: delete it, or give another name' if stage == 'output' else '')
    if not isinstance(error, TallyLockError) or stage in ('arguments', 'anchor'):
        return fallback
    text = error.message
    if not isinstance(text, str):
        return fallback
    # Portable-path diagnostics intentionally identify the rejected explicit
    # filename. Their repr-encoded paths may themselves contain colons.
    path_prefixes = ('invalid artifact path: ', 'artifact path is not NFC: ',
                     'control character in artifact path: ', 'artifact path collision: ',
                     'artifact path exceeds 1024 bytes: ', 'artifact path exceeds 2048 bytes: ',
                     'invalid artifact component in ', 'artifact component exceeds 255 bytes in ')
    if text.startswith(path_prefixes):
        message = text
    else:
        prefix = text.split(':', 1)[0]
        if prefix in {'duplicate JSON key', 'unsupported format', 'unsupported profile',
                      'unsupported tree_algorithm', 'unsupported kind', 'undeclared attempt',
                      'invalid JSON', 'format must be a string', 'JSON floating-point values are not permitted',
                      'JSON integers must be within the safe integer range', 'JSON nesting exceeds 64 levels',
                      'TallyLock writes files only on Linux and macOS. On Windows, use WSL or a Linux container'}:
            message = prefix
        else:
            match = re.fullmatch(r'invalid (?:manifest|result|event|inclusion|chain|fixtureDataset|fixtureScores|inventory entry) at (.+)', prefix)
            if match is None:
                return fallback
            # Schema values appear only after the diagnostic delimiter. Permit
            # property locations from the trusted packaged schema, never
            # arbitrary instance keys or a jsonschema instance/body rendering.
            from .schema import _SCHEMA

            def properties(value):
                if isinstance(value, dict):
                    names = set(value.get('properties', {}))
                    for child in value.values():
                        names.update(properties(child))
                    return names
                if isinstance(value, list):
                    return set().union(*(properties(child) for child in value))
                return set()

            location = match.group(1)
            known = properties(_SCHEMA)
            if location != '<root>' and not all(
                    part in known or re.fullmatch(r'[0-9]{1,16}', part)
                    for part in location.split('.')):
                return fallback
            message = prefix
    return ''.join(char if char.isprintable() else ' ' for char in message[:2048]).strip() or fallback


def main(argv=None) -> int:
    """Run one explicit command and return its process status."""
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ['help']:
        command = _recognized(argv[1:])
        argv = [*(command.split('.') if command else argv[1:2]), '--help']
    report = _report(_recognized(argv))
    phase = ['arguments']
    human = _human_mode(argv)
    context = {}
    try:
        parser = _parser()
        if not argv:
            from . import start
            parser._print_message(start.GUIDE, sys.stdout)
            return 0
        try:
            args = parser.parse_args(argv)
        except SystemExit as error:
            return int(error.code)
        if args.json and args.human:
            raise _Shown("Choose one of --json and --human.", code=2)
        human = args.human or (not args.json and human)
        args.human_mode = human
        selected = getattr(args, 'receipt', None)
        context = {'receipt': None if selected is None else str(selected)}
        args.render_context = context
        phase[0] = 'input'
        code = _emit(_dispatch(args, report, phase), human, context)
        _warn(context.get('after'))
        return code
    except KeyboardInterrupt as error:
        # A signal that TallyLock handles itself keeps the exit code a shell gives it.
        report['code'] = 128 + getattr(error, 'signum', 2)
        if getattr(error, 'waited', None) is not None:
            context['waited'] = True
            _note_pending(args, [error.waited])
        if phase[0] == 'anchor':
            report['anchor_action'] = {'state': 'interrupted', 'report': None}
        report['errors'] = [{'stage': 'interrupt', 'code': report['code'],
                             'message': getattr(error, 'message', 'Command interrupted')}]
    except (TallyLockError, OSError) as error:
        report['code'] = error.code if isinstance(error, TallyLockError) else 5
        report['errors'] = [{'stage': phase[0], 'code': report['code'],
                             'message': _diagnostic(error, phase[0])}]
    except Exception:
        report['code'] = 5
        report['errors'] = [{'stage': phase[0], 'code': 5, 'message': 'Internal command failure'}]
    return _emit(report, human, context)
