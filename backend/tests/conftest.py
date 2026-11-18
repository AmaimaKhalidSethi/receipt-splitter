from hypothesis import HealthCheck, settings

# Many examples by default; CI and local runs are deterministic enough because Hypothesis
# stores failing examples in .hypothesis/ and replays them.
settings.register_profile(
    "default", max_examples=500, deadline=None, suppress_health_check=[HealthCheck.too_slow]
)
settings.load_profile("default")
