from hydra_schemas.execution import OrderIntent


class PaperExecutionAdapter:
    def submit(self, intent: OrderIntent) -> dict[str, str]:
        return {"intent_id": intent.intent_id, "status": "accepted", "mode": "paper"}

