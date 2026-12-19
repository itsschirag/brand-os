"""The Brand Builder: step-by-step checks and suggestions that take a new brand from sample values to an approved
brand and a brand book (spec-phase05-brand-builder, ADR-011).

Every function here is pure over the models: it takes a Core, settings and records, and returns a shape from
contracts.py. Nothing here writes a file, approves anything or calls a store writer (BR-BB-01, BR-BB-06); a person
approves every choice through the store's proposals. Connectors reach these functions through brandos.service.
"""
