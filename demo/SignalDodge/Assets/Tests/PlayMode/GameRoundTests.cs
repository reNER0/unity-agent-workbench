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

        private static void RecordState(string phase, PilotState state)
        {
            string alive = state.IsAlive ? "true" : "false";
            TestContext.WriteLine($"WORKBENCH_STATE {{\"phase\":\"{phase}\",\"score\":{state.Score},\"alive\":{alive}}}");
        }
    }
}
