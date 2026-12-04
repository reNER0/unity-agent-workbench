namespace SignalDodge
{
    public sealed class PilotState
    {
        public int Score { get; private set; }
        public bool IsAlive { get; private set; } = true;

        public void Dodge()
        {
            if (IsAlive)
                Score++;
        }

        public void Hit()
        {
            IsAlive = false;
        }
    }
}
