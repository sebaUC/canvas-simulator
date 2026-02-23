from fastapi import APIRouter, Request

router = APIRouter()


@router.get("/health")
def health(request: Request) -> dict:
    tm = request.app.state.time_machine
    db = request.app.state.db
    return {
        "status": "ok",
        "historical_now": str(tm.historical_now()),
        "simulation_now": str(tm.simulation_now()),
        "students": db.count_students(),
    }
