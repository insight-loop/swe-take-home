"""Diagnostic Assist: turns unlabelled closed service cases into a root-cause catalogue.

The implemented component is the offline path that gives the rest of the system its units:

    cases -> LLM extraction -> deterministic validation -> per-family cause catalogue
                                                          -> review queue for humans

See ``pipeline.py`` for how it fits into the full system and ``stubs.py`` for the
stages that are described but not built.
"""
