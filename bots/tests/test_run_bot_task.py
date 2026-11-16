from unittest.mock import patch

from django.test import TestCase

from bots.models import Bot, BotStates, Organization, Project
from bots.tasks.run_bot_task import run_bot


class RunBotTaskTest(TestCase):
    def setUp(self):
        organization = Organization.objects.create(name="Test Org")
        self.project = Project.objects.create(name="Test Project", organization=organization)

    def _bot(self, state):
        return Bot.objects.create(project=self.project, meeting_url="https://meet.google.com/abc-defg-hij", state=state)

    @patch("bots.tasks.run_bot_task.BotController")
    def test_runs_staged_and_joining_bots(self, controller):
        for state in (BotStates.STAGED, BotStates.JOINING):
            bot = self._bot(state)
            run_bot.run(bot.id)
            controller.assert_called_with(bot.id)
        self.assertEqual(controller.return_value.run.call_count, 2)

    @patch("bots.tasks.run_bot_task.BotController")
    def test_skips_redelivered_task_of_finished_or_running_bot(self, controller):
        # A redelivered task must not start a bot that already ended, failed or is mid-meeting.
        for state in (BotStates.ENDED, BotStates.FATAL_ERROR, BotStates.DATA_DELETED, BotStates.JOINED_RECORDING, BotStates.SCHEDULED):
            run_bot.run(self._bot(state).id)
        run_bot.run(999999)  # bot deleted
        controller.assert_not_called()
