using NUnit.Framework;

namespace SignalDodge.Tests
{
    public class PilotStateTests
    {
        [Test]
        public void DodgingIncreasesScore()
        {
            var pilot = new PilotState();
            pilot.Dodge();
            Assert.That(pilot.Score, Is.EqualTo(1));
        }

        [Test]
        public void DirectHitEndsTheRoundAndStopsScoring()
        {
            var pilot = new PilotState();
            pilot.Hit();
            pilot.Dodge();
            Assert.That(pilot.IsAlive, Is.False);
            Assert.That(pilot.Score, Is.Zero);
        }
    }
}
