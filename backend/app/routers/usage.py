from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user
from app.db import get_db
from app.models import User, UsageLog
from app.schemas import UsageSummaryResponse

router = APIRouter(prefix="/usage", tags=["usage"])


@router.get("/me", response_model=UsageSummaryResponse)
async def get_my_usage(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(
            func.coalesce(func.sum(UsageLog.input_tokens), 0),
            func.coalesce(func.sum(UsageLog.output_tokens), 0),
            func.coalesce(func.sum(UsageLog.estimated_cost_usd), 0.0),
            func.count(UsageLog.id),
        ).where(UsageLog.user_id == user.id)
    )
    input_tokens, output_tokens, cost, count = result.one()
    return UsageSummaryResponse(
        total_input_tokens=int(input_tokens),
        total_output_tokens=int(output_tokens),
        total_estimated_cost_usd=float(cost),
        request_count=int(count),
    )
