class DomainError(Exception):
    """Classe base para todos os erros de domínio da aplicação."""


class DrugNotFoundError(DomainError):
    """Exceção lançada quando um medicamento solicitado não é encontrado."""


class InvalidFilterError(DomainError):
    """Exceção lançada quando filtros fornecidos para busca são inválidos."""


class NotFoundDomainError(DomainError):
    """Exceção base para recursos não encontrados."""


class BadRequestDomainError(DomainError):
    """Exceção base para requisições inválidas ou regras de negócio violadas."""


class MedicalDeviceNotFoundError(NotFoundDomainError):
    """Exceção lançada quando nenhum dispositivo médico é encontrado."""


class ConferenceNotFoundError(NotFoundDomainError):
    """Exceção lançada quando uma conferência não é encontrada."""


class ConferenceItemNotFoundError(NotFoundDomainError):
    """Exceção lançada quando um item da conferência não é encontrado."""


class ConferenceCandidateNotFoundError(NotFoundDomainError):
    """Exceção lançada quando um candidato do item não é encontrado."""


class InvalidExcelProposalError(BadRequestDomainError):
    """Exceção lançada quando a planilha Excel importada é inválida."""


class InvalidDecisionError(BadRequestDomainError):
    """Exceção lançada quando os dados da decisão sanitária são inválidos."""


class ConferenceFinalizationError(BadRequestDomainError):
    """Exceção lançada quando a conferência não pode ser finalizada."""


class CommercialKnowledgeUnavailableError(DomainError):
    """Exceção lançada quando as tabelas de conhecimento comercial não estão disponíveis no banco."""


class OperationalMemoryUnavailableError(DomainError):
    """Exceção lançada quando as tabelas de memória operacional não estão disponíveis no banco."""
