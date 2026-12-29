from time import perf_counter

from ava.config import Settings
from ava.provider import Ollama

if __name__ == "__main__":
    client = Ollama(Settings())
    print(client.models())
    t = perf_counter()
    response = client.chat(
        [dict(role="user", content="Utilise l'outil pour régler un niveau à 30.")],
        [
            dict(
                type="function",
                function=dict(
                    name="niveau",
                    description="Régler un niveau",
                    parameters=dict(
                        type="object", properties={"valeur": {"type": "integer"}}, required=["valeur"]
                    ),
                ),
            )
        ],
    )
    print(response, round(perf_counter() - t, 3))
    call = response["tool_calls"][0]["function"]
    assert call["name"] == "niveau" and call["arguments"] == {"valeur": 30}
