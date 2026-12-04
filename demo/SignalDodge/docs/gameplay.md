# Signal Dodge gameplay contract

## Lanes and controls
The pilot starts in the center of three lanes. A/D and the arrow keys move one lane at a time. Input cannot move the pilot beyond the left or right lane.

## Score and collision
Each signal crossing the pilot line in a different lane awards one point. A signal in the same lane ends the round. After a collision the score is frozen. Keep collision and scoring independent of presentation changes.

## Restart
R or Space starts a fresh round after a hit. It clears the score, removes old signals and recenters the pilot. Pressing either key during a live round does not restart the round.
