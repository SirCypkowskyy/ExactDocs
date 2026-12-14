"""The instance's secret key and what is sealed or derived with it.

- ``box``: the instance's secret box (Fernet) and its key file.
- ``instance``: open the instance's boxes and derive purpose-specific cache keys.
- ``ai_keys``: the AI provider box and the HyDE and agent cache keys.
"""
