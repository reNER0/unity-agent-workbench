using System.Collections;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.TestTools;

namespace SignalDodge.Tests
{
    public sealed class StreakContractTests
    {
        [UnityTest]
        public IEnumerator LiveCrossingsUnlockStreakAtFiveAndRestartClearsIt()
        {
            var game = new GameObject("Streak evaluation").AddComponent<SignalDodgeGame>();
            try
            {
                for (int i = 0; i < 4; i++)
                {
                    game.SpawnSignal(-1, -2f);
                    game.AdvanceSignals(1f);
                }
                Assert.That(game.State.Score, Is.EqualTo(4));
                Assert.That(game.State.HasFiveDodgeStreak, Is.False);

                game.SpawnSignal(-1, -2f);
                game.AdvanceSignals(1f);
                Assert.That(game.State.Score, Is.EqualTo(5));
                Assert.That(game.State.HasFiveDodgeStreak, Is.True);

                game.SpawnSignal(0, -2f);
                game.AdvanceSignals(1f);
                Assert.That(game.State.IsAlive, Is.False);
                Assert.That(game.State.Score, Is.EqualTo(5));
                Assert.That(game.State.HasFiveDodgeStreak, Is.True);

                game.ResetRound();
                Assert.That(game.State.IsAlive, Is.True);
                Assert.That(game.State.Score, Is.Zero);
                Assert.That(game.State.HasFiveDodgeStreak, Is.False);
            }
            finally
            {
                Object.Destroy(game.gameObject);
            }
            yield return null;
        }
    }
}
