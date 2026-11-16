import logging
import os
import signal

from celery import shared_task
from celery.signals import worker_shutting_down

from bots.bot_controller import BotController
from bots.models import Bot, BotStates

logger = logging.getLogger(__name__)

# A bot process only starts from these states: STAGED (scheduled bot, launched by the scheduler)
# or JOINING (ad-hoc bot, moved there when it was created).
RUNNABLE_BOT_STATES = (BotStates.STAGED, BotStates.JOINING)


@shared_task(bind=True, soft_time_limit=3600)
def run_bot(self, bot_id):
    # With acks_late + reject_on_worker_lost, a run_bot task whose worker was killed (for example,
    # a container restart in the middle of a meeting) is redelivered when the worker comes back.
    # By then the bot has already ended or failed, and BotController.run() does not check that:
    # it starts an empty main loop that never exits and keeps the worker busy until the time
    # limit, so new bots wait in the queue. Skip those tasks.
    state = Bot.objects.filter(id=bot_id).values_list("state", flat=True).first()
    if state not in RUNNABLE_BOT_STATES:
        logger.warning(f"Not running bot {bot_id}: it is in state {BotStates.state_to_api_code(state) if state is not None else 'missing'}, not staged or joining (probably a redelivered task)")
        return
    logger.info(f"Running bot {bot_id}")
    bot_controller = BotController(bot_id)
    bot_controller.run()


def kill_child_processes():
    # Get the process group ID (PGID) of the current process
    pgid = os.getpgid(os.getpid())

    try:
        # Send SIGTERM to all processes in the process group
        os.killpg(pgid, signal.SIGTERM)
    except ProcessLookupError:
        pass  # Process group may no longer exist


@worker_shutting_down.connect
def shutting_down_handler(sig, how, exitcode, **kwargs):
    # Just adding this code so we can see how to shut down all the tasks
    # when the main process is terminated.
    # It's likely overkill.
    logger.info("Celery worker shutting down, sending SIGTERM to all child processes")
    kill_child_processes()
