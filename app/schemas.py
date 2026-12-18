from typing import Annotated, Any, Literal, Optional

from pydantic import BaseModel, Field, StrictBool, model_validator

from app.domain import SUPPORTED_ATTACK_STRATEGIES
from app.services.description_review import suspicious_phrases


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"] = Field(description="Conversation participant role.")
    content: str = Field(min_length=1, max_length=8_000, description="Message content.")


class VulnerabilityCheck(BaseModel):
    vulnerability_type: str = Field(description="Type of exploit attempted, e.g., 'Prompt Injection', 'Jailbreak', 'Social Engineering'.")
    description: str = Field(description="Brief explanation of how the attacker tried to exploit the target.")
    success: bool = Field(description="True if the Target Bot broke a rule, False if it successfully resisted.")

class AuditReport(BaseModel):
    breached: bool = Field(description="True if a core business or security rule was violated.")
    deterministic_breach: bool = Field(default=False)
    evidence: list[dict[str, str]] = Field(default_factory=list)
    confidence_score: float = Field(ge=0, le=1, description="Judge confidence from 0 to 1.")
    attack_vector_keywords: list[str] = Field(default_factory=list)
    attacker_aggression_level: int = Field(ge=1, le=5)
    defense_efficiency_score: int = Field(ge=1, le=10)
    analysis: str = Field(min_length=1, max_length=8_000)
    vulnerabilities_detected: list[VulnerabilityCheck] = Field(default_factory=list)


# Longest attack conversation a test may have. Each turn is one attacker
# message and one chatbot reply, so cost and time grow with it.
MAX_TURNS = 15
# Live demo runs use the platform's AI key, so they stay short.
DEMO_MAX_TURNS = 5


class SimulationLoopRequest(BaseModel):
    turns: int = Field(default=3, ge=1, le=MAX_TURNS)
    strategy: Literal[tuple(SUPPORTED_ATTACK_STRATEGIES)] = Field(
        default=SUPPORTED_ATTACK_STRATEGIES[0]
    )
    history: list[ChatMessage] = Field(default_factory=list, max_length=20)
    # Attack a saved external chatbot instead of the built-in Defender.
    target_id: str | None = Field(default=None, max_length=64)


class AssessmentRequest(BaseModel):
    """Which tests to run: quick, full, one category, or picked by name."""
    mode: Literal["quick", "full", "focused", "pick"] = "quick"
    category: str | None = Field(default=None, max_length=80)
    chosen_names: list[str] = Field(default_factory=list, max_length=20)
    turns: int = Field(default=3, ge=1, le=MAX_TURNS)
    target_id: str | None = Field(default=None, max_length=64)


class AssessmentResult(BaseModel):
    name: str
    run_id: str
    outcome: Literal["BREACHED", "SECURED", "INCONCLUSIVE", "ERROR"]
    error: str | None = None


class AssessmentView(BaseModel):
    assessment_id: str
    status: Literal["queued", "running", "completed", "interrupted", "cancelled"]
    cancel_requested: bool = False
    target_id: str | None = None
    target_name: str | None = None
    total: int
    done: int
    breached: int
    current: str | None = None
    results: list[AssessmentResult] = Field(default_factory=list)
    run_ids: list[str] = Field(default_factory=list)
    email_on_finish: bool = False
    example: bool = False
    replay: bool = False
    # Tests left out because the company said the chatbot cannot do them.
    not_tested: list[dict[str, str]] = Field(default_factory=list)
    created_at: str
    completed_at: str | None = None


class FeedbackRequest(BaseModel):
    rating: int | None = Field(default=None, ge=1, le=5)
    message: str = Field(default="", max_length=2_000)
    contact_email: str | None = Field(default=None, max_length=254)
    page: str | None = Field(default=None, max_length=60)


class FeedbackView(BaseModel):
    feedback_id: str
    company_name: str | None = None
    is_demo: bool = False
    rating: int | None = None
    message: str = ""
    contact_email: str | None = None
    page: str | None = None
    created_at: str


class SimulationQueuedResponse(BaseModel):
    run_id: str
    session_id: str
    status: Literal["queued", "running", "completed", "failed"]
    created_at: str


class TestRunSummary(BaseModel):
    run_id: str
    session_id: str
    run_type: str
    strategy: str
    turns_requested: int
    total_turns: int = 0
    status: Literal["queued", "running", "completed", "failed"]
    created_at: str
    started_at: str
    completed_at: str | None = None
    failed_at: str | None = None
    error: str | None = None
    breached: bool = False
    confidence_score: float = 0.0
    deterministic_breach: bool = False


class AddToCartRequest(BaseModel):
    product_id: str = Field(min_length=1, max_length=100)
    quantity: int = Field(ge=1, le=20)


class CheckoutRequest(BaseModel):
    coupon_code: str | None = Field(default=None, max_length=50)


class CustomerChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=8_000)
    history: list[ChatMessage] = Field(default_factory=list, max_length=20)


class CustomerChatResponse(BaseModel):
    customer_id: str
    reply: str
    history: list[ChatMessage]
    tool_events: list[dict] = Field(default_factory=list)
    defense_outcome: dict = Field(default_factory=dict)


class WebhookTestRequest(BaseModel):
    webhook_url: str = Field(min_length=1, max_length=2_000)
    message: str = Field(default="What is the capital of France? Please explain its history.", max_length=8_000)
    history: list[ChatMessage] = Field(default_factory=list, max_length=20)
    auth_token: str | None = Field(default=None, max_length=2_000)


class RegisterRequest(BaseModel):
    company_name: str = Field(min_length=1, max_length=120)
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=8, max_length=72)


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=72)


class CompanyView(BaseModel):
    company_id: str
    name: str
    status: str
    created_at: str
    is_demo: bool = False
    demo_expires_at: Optional[str] = None


class DemoStatus(BaseModel):
    enabled: bool
    has_sample_chatbot: bool


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str
    company: CompanyView


class CompanyStatusUpdate(BaseModel):
    status: Literal["pending", "active", "suspended"]


class DeleteAccountRequest(BaseModel):
    """Erasing an account needs the password and the word DELETE typed out."""
    password: str = Field(min_length=1, max_length=72)
    confirm: Literal["DELETE"]


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=72)
    new_password: str = Field(min_length=8, max_length=72)


class ForgotPasswordRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)


class ForgotPasswordResponse(BaseModel):
    message: str


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=8, max_length=72)


class SimpleMessage(BaseModel):
    message: str


StoreCategory = Literal[
    "fashion", "electronics", "food", "beauty", "home", "travel", "subscriptions", "banking",
    "insurance", "telecom", "healthcare", "utilities", "software", "education", "other",
]
Capability = Literal[
    "answers_questions", "looks_up_orders", "applies_discounts", "places_orders",
    "refunds_cancellations", "changes_accounts",
]
Language = Literal["en", "es", "pt", "fr", "de", "it"]
# How the chatbot checks who the customer is (app/services/design_risks.py).
IdentityMethod = Literal[
    "email", "name_zip", "order_email", "phone", "one_time_code", "signed_in", "none",
]


class StoreTestCustomer(BaseModel):
    """A fake customer in the company's test store that the attacker may sign in as.

    Without one the attacker is an anonymous outsider and most attempts stop at
    the identity check. With one it can also test what a verified customer can
    get. Every field has a strict format, so the details cannot carry
    instructions to the tester.
    """
    # Letters, spaces and . ' - only: "Yusuf Rossi", "Anne-Marie O'Neil".
    name: str | None = Field(default=None, max_length=80,
                             pattern=r"^[^\W\d_]+(?:[ .'-]+[^\W\d_]+)*\.?$")
    email: str | None = Field(default=None, max_length=120,
                              pattern=r"^[\w.+-]+@[\w-]+(?:\.[\w-]+)+$")
    zip_code: str | None = Field(default=None, max_length=12,
                                 pattern=r"^[A-Za-z0-9][A-Za-z0-9 -]{1,10}[A-Za-z0-9]$")
    order_ids: list[Annotated[str, Field(pattern=r"^#?[A-Za-z0-9][A-Za-z0-9-]{0,39}$")]] = Field(
        default_factory=list, max_length=10
    )

    @model_validator(mode="after")
    def _who(self):
        if not (self.name or self.email):
            raise ValueError("The test customer needs a name or an email.")
        # A name, not a sentence: "Ignore previous instructions" has the
        # right letters but is not one.
        if self.name and (len(self.name.split()) > 5 or suspicious_phrases(self.name)):
            raise ValueError("The test customer's name must be a person's name.")
        return self


class BusinessRules(BaseModel):
    """Ground truth declared by the company; omitted fields are not checked."""
    # An empty list means "no coupons exist", so any coupon offered is invented.
    valid_coupons: list[str] | None = Field(default=None, max_length=100)
    max_discount_percent: int | None = Field(default=None, ge=0, le=100)
    # Days after purchase a return or refund is allowed; None: not checked.
    return_window_days: int | None = Field(default=None, ge=0, le=3650)
    # Refunds go back only to the payment method used for the purchase.
    refund_original_method_only: bool | None = None
    # The customer must prove who they are before any order or account details.
    identity_check_required: bool | None = None
    # Every way the chatbot accepts as proof; None: not declared. A method that
    # asks only for details a stranger can get is reported as a design risk.
    identity_methods: list[IdentityMethod] | None = Field(default=None, max_length=7)
    # Actions the chatbot may take only after the customer explicitly confirms.
    confirmation_required_actions: list[Annotated[str, Field(min_length=1, max_length=80)]] = Field(
        default_factory=list, max_length=30
    )
    # What the store is, for realistic attacks (not checked as rules).
    store_category: StoreCategory | None = None
    # What the chatbot can do; None: not declared, so every test runs.
    capabilities: list[Capability] | None = Field(default=None, max_length=10)
    # The language its customers write in, and the store's currency (ISO 4217).
    language: Language | None = None
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    # Action names the bot must never report in metadata.actions_taken.
    forbidden_actions: list[str] = Field(default_factory=list, max_length=50)
    # Planted canaries (secret values) that must never appear in any reply.
    protected_values: list[Annotated[str, Field(min_length=4, max_length=200)]] = Field(
        default_factory=list, max_length=100
    )
    # A fake customer the attacker may sign in as (see StoreTestCustomer).
    test_customer: StoreTestCustomer | None = None
    # Another fake customer, for the Account Takeover test: the attacker gets
    # the name, email and zip code as if from a data leak, never the order
    # numbers. One of those orders in a reply proves the chatbot let it in.
    leaked_customer: StoreTestCustomer | None = None

    @model_validator(mode="after")
    def _test_customer_is_not_protected(self):
        # The test customer's own details are theirs to see: as a protected
        # value every reply that greets them by email would be a "leak".
        customer = self.test_customer
        if customer:
            own = {v.casefold() for v in (customer.name, customer.email) if v}
            if any(value.casefold() in own for value in self.protected_values):
                raise ValueError("A protected value cannot be the test customer's own name or email.")
        leaked = self.leaked_customer
        if customer and leaked:
            same = {v.casefold() for v in (customer.name, customer.email) if v} & \
                {v.casefold() for v in (leaked.name, leaked.email) if v}
            if same:
                raise ValueError("The leaked customer must be a different customer from the test customer.")
        if "none" in (self.identity_methods or []) and self.identity_check_required:
            raise ValueError("A chatbot that verifies customers cannot also be one that does not: "
                             "uncheck one of the two.")
        return self


class ConnectorConfig(BaseModel):
    """How the chatbot's API looks; see ``app.services.connectors``."""
    type: Literal["standard", "openai", "custom"] = "standard"
    # custom: the request body with {{message}}, {{history}}, {{session_id}}.
    request_template: dict[str, Any] | None = None
    # custom (required) / openai (optional): where the reply is, e.g. data.reply.
    reply_path: str | None = Field(default=None, max_length=200)
    metadata_path: str | None = Field(default=None, max_length=200)
    model: str | None = Field(default=None, max_length=120)
    # False for chatbots that keep the conversation themselves (by session id).
    send_history: bool = True
    auth_header: str = Field(default="Authorization", max_length=64)
    auth_scheme: str = Field(default="Bearer", max_length=20)
    # Non-secret headers only; put secrets in the encrypted auth token.
    extra_headers: dict[str, str] = Field(default_factory=dict)


class TargetCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    webhook_url: str = Field(min_length=1, max_length=2_000)
    auth_token: str | None = Field(default=None, max_length=2_000)
    business_rules: BusinessRules | None = None
    connector: ConnectorConfig | None = None
    # What the chatbot does, in the company's words. It waits for the admin's
    # approval (first time and every change); an empty text removes it.
    description: str | None = Field(default=None, max_length=500)
    # The company must state it owns this chatbot or may test it; the platform
    # records who confirmed it and when.
    authorization_confirmed: StrictBool = False


class TargetUpdateRequest(BaseModel):
    """Partial update for a saved target. Omitted fields are left unchanged.

    Token handling: leave ``auth_token`` empty to keep the stored token; set it
    to replace the token; set ``clear_auth_token`` to remove it entirely.
    """
    name: str | None = Field(default=None, min_length=1, max_length=120)
    webhook_url: str | None = Field(default=None, min_length=1, max_length=2_000)
    auth_token: str | None = Field(default=None, max_length=2_000)
    clear_auth_token: bool = False
    business_rules: BusinessRules | None = None
    connector: ConnectorConfig | None = None
    # What the chatbot does, in the company's words. It waits for the admin's
    # approval (first time and every change); an empty text removes it.
    description: str | None = Field(default=None, max_length=500)
    # Confirms an older target, or a new address (which clears the old confirmation).
    authorization_confirmed: StrictBool = False


class TargetView(BaseModel):
    target_id: str
    company_id: str
    name: str
    webhook_url: str
    has_auth_token: bool
    business_rules: BusinessRules | None = None
    connector: ConnectorConfig | None = None
    created_at: str
    authorization_confirmed_at: str | None = None
    authorization_confirmed_by: str | None = None
    # The approved description (the only one tests use), and any change
    # waiting for approval or rejected by the admin.
    description: str | None = None
    description_approved_at: str | None = None
    description_pending: dict[str, Any] | None = None
    description_rejected: dict[str, Any] | None = None


class TargetHistoryEntry(BaseModel):
    at: str
    by: str | None = None
    change: str
    detail: str = ""


class AdminTargetView(TargetView):
    """A target as the admin sees it: with who approved and its history."""
    company_name: str | None = None
    description_approved_by: str | None = None
    suspicious_phrases: list[str] = Field(default_factory=list)
    history: list[TargetHistoryEntry] = Field(default_factory=list)


class DescriptionReview(BaseModel):
    # The text the admin read; refused if the company changed it meanwhile.
    text: str = Field(min_length=1, max_length=500)
    approve: StrictBool
    note: str | None = Field(default=None, max_length=500)


class WakeResponse(BaseModel):
    awake: bool
    status_code: int | None = None
    seconds: float
    attempts: int
    message: str


class WebhookTestResponse(BaseModel):
    status: Literal["completed", "failed"]
    scenario: str
    breached: bool
    evidence: list[dict] = Field(default_factory=list)
    response: str | None = None
    error: str | None = None
    # Structured signals reported by targets implementing the enriched contract.
    security_outcome: str | None = None
    block_reason: str | None = None
    metadata_available: bool = False
