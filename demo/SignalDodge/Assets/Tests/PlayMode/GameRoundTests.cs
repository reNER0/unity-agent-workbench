using System.Collections;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.TestTools;

namespace SignalDodge.Tests
{
    public sealed class GameRoundTests
    {
        [UnityTest]
        public IEnumerator CrossingSignalsScoreHitAndReset()
        {
            var game = new GameObject("Signal Dodge test").AddComponent<SignalDodgeGame>();
            try
            {
                game.SpawnSignal(-1, -2f);
                game.AdvanceSignals(1f);
                Assert.That(game.State.Score, Is.EqualTo(1));
                Assert.That(game.State.IsAlive, Is.True);
                RecordState("dodge", game.State);

                game.SpawnSignal(0, -2f);
                game.AdvanceSignals(1f);
                Assert.That(game.State.IsAlive, Is.False);
                Assert.That(game.State.Score, Is.EqualTo(1));
                RecordState("hit", game.State);

                game.SpawnSignal(0, -2f);
                game.ResetRound();
                game.AdvanceSignals(1f);
                Assert.That(game.State.IsAlive, Is.True);
                Assert.That(game.State.Score, Is.Zero);
                RecordState("restart", game.State);
            }
            finally
            {
                Object.Destroy(game.gameObject);
            }
            yield return null;
        }

        [UnityTest]
        public IEnumerator InputStaysInRangeAndRestartsOnlyAfterAHit()
        {
            var game = new GameObject("Signal Dodge input test").AddComponent<SignalDodgeGame>();
            try
            {
                game.State.Dodge();
                Assert.That(game.HandleInput(left: true, right: false, restart: true), Is.True);
                game.HandleInput(left: true, right: false, restart: false);
                Assert.That(game.Lane, Is.EqualTo(-1));
                Assert.That(game.State.Score, Is.EqualTo(1));

                for (int step = 0; step < 3; step++)
                    game.HandleInput(left: false, right: true, restart: false);
                Assert.That(game.Lane, Is.EqualTo(1));

                game.State.Hit();
                Assert.That(game.HandleInput(left: true, right: false, restart: false), Is.False);
                Assert.That(game.Lane, Is.EqualTo(1));
                Assert.That(game.State.IsAlive, Is.False);

                Assert.That(game.HandleInput(left: false, right: false, restart: true), Is.False);
                Assert.That(game.Lane, Is.Zero);
                Assert.That(game.State.Score, Is.Zero);
                Assert.That(game.State.IsAlive, Is.True);
            }
            finally
            {
                Object.Destroy(game.gameObject);
            }
            yield return null;
        }

        [UnityTest]
        public IEnumerator RestartDestroysQueuedSignalsAndAllowsNewScoring()
        {
            var game = new GameObject("Signal Dodge cleanup test").AddComponent<SignalDodgeGame>();
            game.enabled = false;
            try
            {
                var oldSignal = game.SpawnSignal(0, -2f);
                game.State.Hit();

                game.ResetRound();
                game.AdvanceSignals(1f);
                Assert.That(game.State.IsAlive, Is.True);
                Assert.That(game.State.Score, Is.Zero);

                yield return null;
                Assert.That(oldSignal == null, Is.True, "The old signal GameObject should be destroyed.");

                game.SpawnSignal(-1, -2f);
                game.AdvanceSignals(1f);
                Assert.That(game.State.IsAlive, Is.True);
                Assert.That(game.State.Score, Is.EqualTo(1));
            }
            finally
            {
                Object.Destroy(game.gameObject);
            }
        }

        private static void RecordState(string phase, PilotState state)
        {
            string alive = state.IsAlive ? "true" : "false";
            TestContext.WriteLine($"WORKBENCH_STATE {{\"phase\":\"{phase}\",\"score\":{state.Score},\"alive\":{alive}}}");
        }
    }
}
