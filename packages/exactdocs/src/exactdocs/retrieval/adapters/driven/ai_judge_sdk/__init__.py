"""The pydantic-ai side of ``ai_judge``: loaded only once a judge rates candidates.

One ``Agent(output_type=list[Rating])`` per search: every candidate rated in a single call,
each rating a positional ID (``c1`` ...) and a whole score from 0 to ``JUDGE_MAX_SCORE``
(bounded by the schema). The prompt delimits the query and the candidates as untrusted text
(``judge_prompt``) and the instructions say so. An output validator refuses ratings that are not
exactly one per candidate given (``judged_scores``), with no retry (``retries=0``): a judge that
names an ID it was not given, which a candidate's text may have asked for, is refused at once and
the search keeps its order. The run is inside the limits of every LLM step (``agent_limits``)
and an output token cap that grows with the candidates (``judge_max_tokens``). The model comes
instrumented from the factory, without content.

A decision model (#735: pydantic-ai's ``DecisionModel``, here the System One API's) writes no
text and fills no list, so it is asked another way, still in one request: the state is the query
and the candidates by position (``decision_state``, sent as JSON), and the output type has one
field per candidate, a number from 0 to 1 whose question is ``DECISION_QUESTION``. pydantic-ai
sends each field as a yes/no question and the field gets the probability of yes; it refuses an
answer that is not exactly one probability per question. The same limits and spend apply.

``_calls`` makes both calls; ``_inputs`` builds the decision state and the output token cap.
"""

from exactdocs.retrieval.adapters.driven.ai_judge_sdk._calls import Rating, decides, judge

__all__ = ["Rating", "decides", "judge"]
