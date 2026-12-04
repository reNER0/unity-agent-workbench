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

                game.SpawnSignal(0, -2f);
                game.AdvanceSignals(1f);
                Assert.That(game.State.IsAlive, Is.False);
                Assert.That(game.State.Score, Is.EqualTo(1));

                game.SpawnSignal(0, -2f);
                game.ResetRound();
                game.AdvanceSignals(1f);
                Assert.That(game.State.IsAlive, Is.True);
                Assert.That(game.State.Score, Is.Zero);
            }
            finally
            {
                Object.Destroy(game.gameObject);
            }
            yield return null;
        }
    }
}
