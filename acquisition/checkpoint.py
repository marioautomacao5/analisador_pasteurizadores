
class CheckpointManager:

    @staticmethod
    def calculate_interval(
        last_checkpoint,
        min_lsn,
        max_lsn,
        increment_function
    ):

        if min_lsn is None or max_lsn is None:
            raise RuntimeError(
                "Limites CDC não disponíveis."
            )

        if min_lsn > max_lsn:
            raise RuntimeError(
                "Limites CDC inconsistentes."
            )

        if last_checkpoint is None:
            return min_lsn, max_lsn

        if last_checkpoint > max_lsn:
            raise RuntimeError(
                "Checkpoint está à frente do CDC."
            )

        from_lsn = increment_function(
            last_checkpoint
        )

        if from_lsn < min_lsn:
            raise RuntimeError(
                "JANELA CDC PERDIDA: o checkpoint está "
                "fora da retenção disponível. "
                "A aquisição foi interrompida para evitar "
                "perda silenciosa de dados."
            )

        if from_lsn > max_lsn:
            return None

        return from_lsn, max_lsn
