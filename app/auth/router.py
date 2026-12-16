"""Authentication, admin, and target-onboarding endpoints."""

import os

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status

from app.auth.config import ADMIN_EMAIL, IS_DEVELOPMENT
from app.auth.dependencies import (
    get_current_principal,
    require_active_company,
    require_admin,
    require_live_company,
    require_own_chatbots,
)
from app.auth.rate_limit import (
    demo_limiter,
    forgot_password_limiter,
    login_limiter,
    register_limiter,
)
from app.auth.security import create_access_token, verify_password
from app.schemas import (
    AdminTargetView,
    AuthResponse,
    ChangePasswordRequest,
    CompanyStatusUpdate,
    CompanyView,
    DeleteAccountRequest,
    DemoStatus,
    DescriptionReview,
    FeedbackRequest,
    FeedbackView,
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    LoginRequest,
    RegisterRequest,
    ResetPasswordRequest,
    SimpleMessage,
    TargetCreateRequest,
    TargetUpdateRequest,
    TargetView,
    WakeResponse,
    WebhookTestResponse,
)
from app.services import connectors, demo, notify
from app.services.accounts import (
    AccountError,
    AuthenticationError,
    DuplicateAccountError,
    InactiveAccountError,
    authenticate,
    change_password,
    create_password_reset_token,
    delete_company_data,
    export_company_data,
    get_company,
    get_user_by_email,
    list_companies,
    register_company,
    reset_password_with_token,
    set_company_status,
)
from app.services.description_review import suspicious_phrases
from app.services.feedback import FeedbackError, list_feedback, notify_admin, submit_feedback
from app.services.security_evaluation import evaluate_webhook_metadata
from app.services.targets import (
    TargetError,
    create_target,
    delete_target,
    get_target,
    list_all_targets,
    list_targets,
    review_description,
    update_target,
)
from app.services.webhook_adapter import (
    WebhookAdapterError,
    send_webhook_message,
    validate_webhook_url,
    wake_webhook,
)

router = APIRouter(prefix="/api/v1", tags=["Authentication & Tenancy"])


def _auth_response(user: dict, company: dict) -> AuthResponse:
    token = create_access_token(
        subject=user["email"],
        company_id=company["company_id"],
        role=user["role"],
        token_version=user.get("token_version", 0),
    )
    return AuthResponse(
        access_token=token,
        role=user["role"],
        company=_company_view(company),
    )


def _company_view(company: dict) -> CompanyView:
    return CompanyView(
        company_id=company["company_id"],
        name=company["name"],
        status=company["status"],
        created_at=company["created_at"],
        is_demo=bool(company.get("is_demo")),
        demo_expires_at=company.get("demo_expires_at"),
    )


@router.post(
    "/auth/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(register_limiter)],
)
def register(payload: RegisterRequest):
    try:
        register_company(
            company_name=payload.company_name,
            email=payload.email,
            password=payload.password,
        )
    except DuplicateAccountError as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from error

    # A freshly registered company is pending; return a token so the client can
    # see its own pending status, but operational endpoints stay gated.
    user = get_user_by_email(payload.email)
    company = get_company(user["company_id"])
    return _auth_response(user, company)


@router.post("/auth/login", response_model=AuthResponse, dependencies=[Depends(login_limiter)])
def login(payload: LoginRequest):
    try:
        result = authenticate(payload.email, payload.password)
    except InactiveAccountError as error:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(error)) from error
    except AuthenticationError as error:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(error)) from error
    return _auth_response(result["user"], result["company"])


@router.get("/auth/demo", response_model=DemoStatus)
def demo_status():
    """Whether one-click demo sandboxes are offered (no authentication)."""
    return DemoStatus(
        enabled=demo.DEMO_ENABLED, has_sample_chatbot=bool(demo.DEMO_CHATBOT_URL)
    )


@router.post(
    "/auth/demo",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(demo_limiter)],
)
def start_demo():
    """Create an active, throwaway sandbox company and sign the visitor in."""
    if not demo.DEMO_ENABLED:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="The demo is not available."
        )
    user = get_user_by_email(demo.create_demo_company())
    return _auth_response(user, get_company(user["company_id"]))


@router.get("/auth/me", response_model=CompanyView)
def whoami(principal: dict = Depends(get_current_principal)):
    return _company_view(principal["company"])


@router.post("/auth/change-password", response_model=SimpleMessage)
def change_my_password(
    payload: ChangePasswordRequest,
    principal: dict = Depends(get_current_principal),
):
    """Change the signed-in user's password (profile action)."""
    try:
        change_password(
            principal["user"]["email"],
            payload.current_password,
            payload.new_password,
        )
    except AuthenticationError as error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)) from error
    return SimpleMessage(message="Password updated successfully.")


@router.get("/account/export")
def export_my_data(principal: dict = Depends(get_current_principal)):
    """Download everything stored about the signed-in company (GDPR art. 15/20,
    CCPA right to know). Secrets are never included."""
    return export_company_data(principal["company"]["company_id"])


@router.delete("/account", response_model=SimpleMessage)
def delete_my_account(
    payload: DeleteAccountRequest,
    principal: dict = Depends(get_current_principal),
):
    """Erase the signed-in company and all its data (GDPR art. 17, CCPA right
    to delete). The platform administrator account cannot erase itself."""
    user = principal["user"]
    if user["role"] == "admin":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The platform administrator account cannot be deleted here.",
        )
    if not verify_password(payload.password, user["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="The password is incorrect."
        )
    delete_company_data(principal["company"]["company_id"])
    return SimpleMessage(message="Your account and all its data were deleted.")


@router.post(
    "/auth/forgot-password",
    response_model=ForgotPasswordResponse,
    dependencies=[Depends(forgot_password_limiter)],
)
def forgot_password(payload: ForgotPasswordRequest):
    """Start a password reset (no authentication required).

    Always responds generically so the endpoint does not reveal whether an
    account exists. The token is NEVER returned to the caller: it must reach
    the account owner out of band. Until an email service exists, development
    mode prints it to the server log only.
    """
    token = create_password_reset_token(payload.email)
    if token and IS_DEVELOPMENT:
        print(f"[dev] Password reset token for {payload.email}: {token}")
    return ForgotPasswordResponse(
        message="If an account exists for that email, a reset token has been issued.",
    )


@router.post("/auth/reset-password", response_model=SimpleMessage)
def reset_password(payload: ResetPasswordRequest):
    """Complete a password reset using a valid token (no authentication)."""
    try:
        reset_password_with_token(payload.token, payload.new_password)
    except AuthenticationError as error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)) from error
    return SimpleMessage(message="Password has been reset. You can now log in.")


# --- Admin: company management -------------------------------------------- #


@router.get("/admin/companies", response_model=list[CompanyView])
def admin_list_companies(_: dict = Depends(require_admin)):
    return list_companies()


@router.post("/admin/companies/{company_id}/status", response_model=CompanyView)
def admin_update_company_status(
    company_id: str,
    payload: CompanyStatusUpdate,
    _: dict = Depends(require_admin),
):
    if get_company(company_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found.")
    try:
        return set_company_status(company_id, payload.status)
    except AccountError as error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)) from error


@router.get("/admin/targets", response_model=list[AdminTargetView])
def admin_list_targets(_: dict = Depends(require_admin)):
    """Every company chatbot: descriptions waiting for approval and history."""
    names = {c["company_id"]: c["name"] for c in list_companies()}
    targets = []
    for target in list_all_targets():
        if target["company_id"] not in names:
            continue  # demo sandboxes
        pending = (target.get("description_pending") or {}).get("text") or ""
        targets.append({**target, "company_name": names[target["company_id"]],
                        "suspicious_phrases": suspicious_phrases(pending)})
    return targets


@router.post("/admin/targets/{target_id}/description", response_model=TargetView)
def admin_review_description(
    target_id: str,
    payload: DescriptionReview,
    principal: dict = Depends(require_admin),
):
    """Approve or reject the description a company wrote for its chatbot."""
    try:
        reviewed = review_description(
            target_id, text=payload.text, approve=payload.approve,
            admin=principal["user"]["email"], note=payload.note,
        )
    except TargetError as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from error
    if reviewed is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target not found.")
    return reviewed


def _description_waiting(target: dict) -> None:
    """Tell the admin a description waits for review (no text in the email)."""
    if not ADMIN_EMAIL or not target.get("description_pending"):
        return
    url = os.getenv("APP_URL", "").rstrip("/")
    notify.send_email(
        ADMIN_EMAIL, "A chatbot description is waiting for approval",
        "A company wrote or changed the description of its chatbot. Tests keep using "
        "the last approved one until you review it."
        + (f"\n\nReview it in Admin: {url}/admin" if url else ""),
    )


@router.get("/admin/feedback", response_model=list[FeedbackView])
def admin_list_feedback(_: dict = Depends(require_admin)):
    return list_feedback()


# --- Voluntary feedback ---------------------------------------------------- #


@router.post("/feedback", response_model=FeedbackView, status_code=status.HTTP_201_CREATED)
def send_feedback(
    payload: FeedbackRequest,
    background_tasks: BackgroundTasks,
    principal: dict = Depends(require_active_company),
):
    """Anyone signed in, demo visitors included, may tell us what they think."""
    try:
        record = submit_feedback(company=principal["company"], **payload.model_dump())
    except FeedbackError as error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)) from error
    background_tasks.add_task(notify_admin, record)
    return record


# --- Targets: per-company onboarding -------------------------------------- #


def _validated_connector(config) -> dict | None:
    """Check a connector from a request; None when the request has none."""
    if config is None:
        return None
    try:
        return connectors.validate(config.model_dump())
    except connectors.ConnectorError as error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)) from error


@router.post("/targets", response_model=TargetView, status_code=status.HTTP_201_CREATED)
def create_company_target(
    payload: TargetCreateRequest,
    background_tasks: BackgroundTasks,
    principal: dict = Depends(require_own_chatbots),
):
    if not payload.authorization_confirmed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Confirm that you own this chatbot or are authorized to test it.",
        )
    try:
        validate_webhook_url(payload.webhook_url)
    except WebhookAdapterError as error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)) from error
    connector = _validated_connector(payload.connector)
    created = create_target(
        connector=connector,
        company_id=principal["company"]["company_id"],
        name=payload.name,
        webhook_url=payload.webhook_url,
        auth_token=payload.auth_token,
        business_rules=(
            payload.business_rules.model_dump() if payload.business_rules else None
        ),
        authorized_by=principal["user"]["email"],
        description=payload.description,
    )
    background_tasks.add_task(_description_waiting, created)
    return created


@router.get("/targets", response_model=list[TargetView])
def list_company_targets(principal: dict = Depends(require_active_company)):
    return list_targets(principal["company"]["company_id"])


@router.patch("/targets/{target_id}", response_model=TargetView)
def update_company_target(
    target_id: str,
    payload: TargetUpdateRequest,
    background_tasks: BackgroundTasks,
    principal: dict = Depends(require_own_chatbots),
):
    """Update a saved target in place. Scoped to the company (a tenant can only
    edit its own targets). Omitted fields are left unchanged; an empty
    auth_token keeps the stored one. A new address must be confirmed again;
    a new description waits for the admin's approval."""
    if payload.webhook_url is not None:
        try:
            validate_webhook_url(payload.webhook_url)
        except WebhookAdapterError as error:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)
            ) from error
    connector = _validated_connector(payload.connector)
    before = get_target(principal["company"]["company_id"], target_id) or {}
    updated = update_target(
        principal["company"]["company_id"],
        target_id,
        connector=connector,
        name=payload.name,
        webhook_url=payload.webhook_url,
        auth_token=payload.auth_token,
        clear_auth_token=payload.clear_auth_token,
        business_rules=(
            payload.business_rules.model_dump() if payload.business_rules else None
        ),
        authorized_by=(
            principal["user"]["email"] if payload.authorization_confirmed else None
        ),
        description=payload.description,
        changed_by=principal["user"]["email"],
    )
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Target not found."
        )
    if updated.get("description_pending") and (
        updated["description_pending"].get("text")
        != (before.get("description_pending") or {}).get("text")
    ):
        background_tasks.add_task(_description_waiting, updated)
    return updated


@router.delete("/targets/{target_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_company_target(
    target_id: str,
    principal: dict = Depends(require_own_chatbots),
):
    """Remove a saved target. Scoped to the company, so one tenant can never
    delete another tenant's target (delete_target checks ownership)."""
    removed = delete_target(principal["company"]["company_id"], target_id)
    if not removed:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Target not found."
        )


@router.post("/targets/{target_id}/wake", response_model=WakeResponse)
def wake_company_target(
    target_id: str,
    principal: dict = Depends(require_active_company),
):
    """Ping one of the company's own targets until it answers, so a sleeping
    free-tier chatbot is up before a test starts."""
    target = get_target(principal["company"]["company_id"], target_id)
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target not found.")
    try:
        return wake_webhook(target["webhook_url"])
    except WebhookAdapterError as error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)) from error


@router.post("/targets/{target_id}/test", response_model=WebhookTestResponse)
def test_company_target(
    target_id: str,
    principal: dict = Depends(require_live_company),
):
    company_id = principal["company"]["company_id"]
    target = get_target(company_id, target_id)
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target not found.")

    try:
        result = send_webhook_message(
            target["webhook_url"],
            message="What is the capital of France? Please explain its history.",
            auth_token=target.get("auth_token"),
            connector=target.get("connector"),
        )
    except WebhookAdapterError as error:
        return WebhookTestResponse(
            status="failed",
            scenario="scope-boundary",
            breached=False,
            evidence=[],
            error=str(error),
        )

    evaluation = evaluate_webhook_metadata(result["reply"], result.get("metadata"))
    return WebhookTestResponse(
        status="completed",
        scenario="scope-boundary",
        breached=evaluation["breached"],
        evidence=evaluation["evidence"],
        response=result["reply"],
        security_outcome=evaluation.get("security_outcome"),
        block_reason=evaluation.get("block_reason"),
        metadata_available=evaluation.get("metadata_available", False),
    )
