"""IPython magic extension: %%hint and %%unlock."""

from __future__ import annotations

from IPython.core.magic import Magics, cell_magic, line_cell_magic, magics_class
from IPython.core.magic_arguments import argument, magic_arguments, parse_argstring
from IPython.display import Markdown, display

from agoria.ai import OPUS, SONNET, call
from agoria.magics.prompts import COACH_SYSTEM, UNLOCK_SYSTEM
from agoria.magics.session import ProblemSession


@magics_class
class AgoriaExtension(Magics):
    """Agoria magic commands for math self-study sessions."""

    def __init__(self, shell):
        super().__init__(shell)
        self._session: ProblemSession | None = None

    # ------------------------------------------------------------------
    # %agoria_problem  (line magic — set up the current problem)
    # ------------------------------------------------------------------

    @magic_arguments()
    @argument("problem", nargs="*", help="Problem text (or leave blank to enter below)")
    @argument("--book", default=None, help="Book slug")
    @argument("--chapter", type=int, default=None, help="Chapter number")
    @argument("--exercise", default=None, help="Exercise identifier")
    def agoria_problem(self, line, cell=None):
        """Set the current problem for the tutor session.

        Usage (line magic):
            %agoria_problem --book lang --chapter 3 --exercise 5

        Usage (cell magic):
            %%agoria_problem --book lang --chapter 3 --exercise 5
            Prove that for all n >= 1, sum_{k=1}^{n} k = n(n+1)/2.
        """
        args = parse_argstring(self.agoria_problem, line)
        problem_text = cell.strip() if cell else " ".join(args.problem)
        if not problem_text:
            print("Provide the problem text as cell body or positional arguments.")
            return

        self._session = ProblemSession(
            problem_text=problem_text,
            book_slug=args.book,
            chapter=args.chapter,
            exercise=args.exercise,
        )
        display(
            Markdown(
                f"**Problem loaded.**  "
                f"{'`' + args.book + '`' if args.book else ''}"
                f"{' ch' + str(args.chapter) if args.chapter else ''}"
                f"{' ex' + args.exercise if args.exercise else ''}\n\n"
                f"> {problem_text[:200]}{'…' if len(problem_text) > 200 else ''}"
            )
        )

    # Register as a line+cell magic
    agoria_problem = line_cell_magic("agoria_problem")(agoria_problem)

    # ------------------------------------------------------------------
    # %%hint  (cell magic — ask the tutor for a nudge)
    # ------------------------------------------------------------------

    def hint(self, line, cell):
        """Ask the guided-coach tutor for a hint.

        Usage:
            %%hint
            I'm trying induction but I can't pin down the base case.
        """
        message = cell.strip()
        if not message:
            print("Describe where you are stuck in the cell body.")
            return

        if self._session is None:
            print(
                "No problem loaded. Run %agoria_problem first, "
                "or set the problem text in the generated session notebook."
            )
            return

        # First hint: prepend the problem statement as context
        if not self._session.history:
            self._session.add_user(
                f"Problem:\n{self._session.problem_text}\n\nWhere I'm stuck:\n{message}"
            )
        else:
            self._session.add_user(message)

        response = call(
            system=COACH_SYSTEM,
            messages=self._session.as_messages(),
            model=SONNET,
        )
        self._session.add_assistant(response)
        self._session.hints_used += 1

        display(Markdown(f"**Tutor** *(hint {self._session.hints_used})*\n\n{response}"))

    # Register as a cell magic
    hint = cell_magic("hint")(hint)

    # ------------------------------------------------------------------
    # %%unlock  (cell magic — request the full solution via Opus)
    # ------------------------------------------------------------------

    def unlock(self, line, cell):
        """Unlock the full solution explanation (uses Claude Opus).

        Usage:
            %%unlock
            I've tried induction and direct proof and I'm completely stuck.
        """
        if self._session is None:
            print("No problem loaded. Run %agoria_problem first.")
            return

        if self._session.unlocked:
            print("Already unlocked. Scroll up to see the full solution.")
            return

        note = cell.strip()
        context = (
            f"Problem:\n{self._session.problem_text}\n\n"
            + (f"Student note: {note}\n\n" if note else "")
            + (
                "Conversation so far:\n"
                + "\n".join(
                    f"{m['role'].title()}: {m['content']}" for m in self._session.as_messages()
                )
                if self._session.history
                else ""
            )
        )

        display(Markdown("*Unlocking full solution via Claude Opus…*"))

        response = call(
            system=UNLOCK_SYSTEM,
            messages=[{"role": "user", "content": context}],
            model=OPUS,
            max_tokens=8192,
        )

        self._session.unlocked = True
        display(Markdown(f"---\n**Full Solution**\n\n{response}"))

    unlock = cell_magic("unlock")(unlock)


def load_ipython_extension(ipython):
    """Entry point called by %load_ext agoria.magics."""
    ipython.register_magics(AgoriaExtension)
