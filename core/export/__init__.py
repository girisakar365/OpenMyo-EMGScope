"""
core/export — Post-hoc export utilities for already-saved trial bundles.

These modules operate ONLY on data already written to disk by
core/dataset_writer.py. They are never called during live acquisition or
recording; they are invoked from UI actions or a CLI after a session is done.

    to_csv.py  — single-trial .npy → .csv conversion
    to_bdf.py  — whole-session concatenation into an annotated BDF+ file
"""
