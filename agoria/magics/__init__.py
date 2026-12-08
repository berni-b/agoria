"""
Agoria IPython magic extension.

Load in a notebook with:
    %load_ext agoria.magics

Then use:
    %%hint
    <your message to the tutor>

    %%unlock
    <optional note — why you're giving up>
"""

from agoria.magics.extension import AgoriaExtension, load_ipython_extension

__all__ = ["load_ipython_extension", "AgoriaExtension"]
