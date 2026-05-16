from hydra_schemas.execution import OrderIntent


class LiveExecutionDisabled(RuntimeError):
    pass


class LiveDisabledAdapter:
    def submit(self, intent: OrderIntent) -> None:
        raise LiveExecutionDisabled(
            f"live execution is disabled; rejected intent {intent.intent_id}"
        )

