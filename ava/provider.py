from typing import Protocol


class Provider(Protocol):
    def chat(self, messages: list, schemas: list) -> dict: ...


class Ollama:
    def __init__(self, cfg):
        from ollama import Client

        self.cfg = cfg
        self.client = Client(
            host=cfg.endpoint,
            timeout=cfg.timeout,
            trust_env=False,
            follow_redirects=False,
            headers={"authorization": "Bearer local"},
        )

    def models(self):
        return [m.model for m in self.client.list().models]

    def release(self):
        self.client.generate(model=self.cfg.model, prompt="", keep_alive=0)

    def chat(self, messages, schemas):
        c = self.cfg
        result = self.client.chat(
            model=c.model,
            messages=messages,
            tools=schemas,
            keep_alive=0 if c.profile == "Économie" else c.keep_alive,
            options=dict(temperature=c.temperature, num_ctx=c.context, num_predict=c.tokens),
        )
        return result.message.model_dump(exclude_none=True)
