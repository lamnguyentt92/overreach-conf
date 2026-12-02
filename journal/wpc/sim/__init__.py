"""Simulate mode: an in-process fake Stuga and fake gateways so the whole pipeline runs without Docker.

The fakes implement only what the WP-C harness uses, from the behaviour documented in
journal/wp-c/stuga/01_SETUP_RECON.md. They prove the pipeline, not Stuga: every prediction about the
real backend stays a prediction until the pilot.
"""
