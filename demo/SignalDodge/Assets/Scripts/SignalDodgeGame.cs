using System.Collections.Generic;
using UnityEngine;

namespace SignalDodge
{
    public sealed class SignalDodgeGame : MonoBehaviour
    {
        private const float LaneWidth = 1.6f;
        private const float PilotY = -3f;
        private readonly List<Transform> signals = new List<Transform>();
        private PilotState state;
        private Transform pilot;
        private Sprite tile;
        private int lane;
        private float untilSignal;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        private static void StartGame()
        {
            new GameObject("Signal Dodge", typeof(SignalDodgeGame));
        }

        private void Awake()
        {
            var camera = Camera.main ?? FindObjectOfType<Camera>();
            if (camera == null)
            {
                var cameraObject = new GameObject("Game Camera", typeof(Camera));
                cameraObject.tag = "MainCamera";
                camera = cameraObject.GetComponent<Camera>();
            }

            camera.transform.position = new Vector3(0, 0, -10);
            camera.orthographic = true;
            camera.orthographicSize = 5;
            camera.clearFlags = CameraClearFlags.SolidColor;
            camera.backgroundColor = new Color32(14, 23, 39, 255);

            var texture = Texture2D.whiteTexture;
            tile = Sprite.Create(texture, new Rect(0, 0, texture.width, texture.height),
                new Vector2(.5f, .5f), texture.width);
            for (int i = -1; i <= 1; i++)
                CreateTile("Lane", new Vector3(i * LaneWidth, 0, 0),
                    new Vector2(1.45f, 10), new Color32(25, 39, 58, 255), -1);

            pilot = CreateTile("Pilot", new Vector3(0, PilotY, 0),
                new Vector2(.8f, .45f), new Color32(80, 225, 203, 255), 1);
            ResetRound();
        }

        internal PilotState State => state;
        internal int Lane => lane;

        internal void ResetRound()
        {
            foreach (var signal in signals)
                Destroy(signal.gameObject);
            signals.Clear();
            state = new PilotState();
            lane = 0;
            pilot.position = new Vector3(0, PilotY, 0);
            untilSignal = 1f;
        }

        private void Update()
        {
            if (!HandleInput(
                Input.GetKeyDown(KeyCode.LeftArrow) || Input.GetKeyDown(KeyCode.A),
                Input.GetKeyDown(KeyCode.RightArrow) || Input.GetKeyDown(KeyCode.D),
                Input.GetKeyDown(KeyCode.R) || Input.GetKeyDown(KeyCode.Space)))
                return;

            untilSignal -= Time.deltaTime;
            if (untilSignal <= 0)
            {
                int nextLane = Random.Range(-1, 2);
                SpawnSignal(nextLane, 5);
                untilSignal = Mathf.Max(.48f, 1.1f - state.Score * .025f);
            }

            AdvanceSignals(Time.deltaTime);
        }

        internal bool HandleInput(bool left, bool right, bool restart)
        {
            if (!state.IsAlive)
            {
                if (restart)
                    ResetRound();
                return false;
            }

            if (left)
                lane = Mathf.Max(-1, lane - 1);
            if (right)
                lane = Mathf.Min(1, lane + 1);
            pilot.position = new Vector3(lane * LaneWidth, PilotY, 0);
            return true;
        }

        internal Transform SpawnSignal(int signalLane, float height)
        {
            var signal = CreateTile("Signal", new Vector3(signalLane * LaneWidth, height, 0),
                new Vector2(.95f, .55f), new Color32(255, 119, 108, 255), 0);
            signals.Add(signal);
            return signal;
        }

        internal void AdvanceSignals(float seconds)
        {
            for (int index = signals.Count - 1; index >= 0; index--)
            {
                var signal = signals[index];
                float previousY = signal.position.y;
                signal.position += Vector3.down * (3.4f + state.Score * .06f) * seconds;
                if (previousY > PilotY && signal.position.y <= PilotY)
                {
                    if (Mathf.Abs(signal.position.x - pilot.position.x) < .5f)
                        state.Hit();
                    else
                        state.Dodge();
                    Destroy(signal.gameObject);
                    signals.RemoveAt(index);
                    if (!state.IsAlive)
                        break;
                }
            }
        }

        private void OnGUI()
        {
            var style = new GUIStyle(GUI.skin.label)
            {
                alignment = TextAnchor.MiddleCenter,
                fontSize = 20,
                fontStyle = FontStyle.Bold
            };
            GUI.Label(new Rect(0, 16, Screen.width, 40), $"SIGNAL DODGE     SCORE {state.Score}", style);
            style.fontSize = 14;
            GUI.Label(new Rect(0, Screen.height - 44, Screen.width, 28),
                state.IsAlive ? "A / D or arrow keys to switch lanes" : "Signal hit. Press R or Space to retry.",
                style);
        }

        private Transform CreateTile(string objectName, Vector3 position, Vector2 size,
            Color color, int order)
        {
            var item = new GameObject(objectName, typeof(SpriteRenderer));
            item.transform.SetParent(transform);
            item.transform.position = position;
            item.transform.localScale = new Vector3(size.x, size.y, 1);
            var renderer = item.GetComponent<SpriteRenderer>();
            renderer.sprite = tile;
            renderer.color = color;
            renderer.sortingOrder = order;
            return item.transform;
        }
    }
}
