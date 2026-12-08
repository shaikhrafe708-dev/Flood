# FloodWatch India: 3-minute demo script

## Before you present (5 minutes earlier)
1. Double-click `selftest.bat`. Wait for "READY for the demo." This also pre-loads results, so every region opens instantly.
2. Double-click `run.bat`. The browser opens the app. Press F11 for full screen.
3. Phone alerts: connect the laptop to your phone's hotspot, make sure the ntfy app is subscribed, press **Send test alert** once, then put the phone where the professor can see it.
4. Start your local AI (Ollama or LM Studio) and ask one question beforehand so the model is loaded and the first answer is fast.
5. If you have real data and a trained model, run an analysis in Real mode once beforehand.
6. Close other heavy programs. Keep the laptop plugged in.

## Click path
| Time | Do this | Say this |
|---|---|---|
| 0:00 | Show the map of India with the glowing region markers | "Floods hit India every monsoon. Clouds block normal satellite cameras, so we use Sentinel-1 radar, which sees through cloud." |
| 0:25 | Click a region, choose the data source, press **Analyze region** | "The backend downloads the radar scenes, an AI model finds the water, and progress streams live to the screen." |
| 0:50 | Let the flood spread on the timeline | "This replays how the flood grew. The graph at the bottom is also the scrubber." |
| 1:10 | Drag the timeline back and forth | "The numbers on the right update with it: area, share of the region, severity." |
| 1:30 | Switch to **Before and after**, drag the divider | "Left is before the flood, right is after. Dark areas in radar are water." |
| 1:55 | Switch to **Radar view**, then back to **Flood extent** | "This is the raw radar scene the model actually sees." |
| 2:10 | Toggle **Risk zones**, click the top zone in the list | "We split the region into zones and rank them by how much is under water." |
| 2:30 | Point at the alerts and the exposure estimate | "The system turns the map into plain warnings and estimates how many people and how much farmland are affected." |
| 2:25 | Press **Ask AI**, click "Summarize this analysis" | "A language model running offline on this laptop answers questions using the project's own numbers." |
| 2:40 | Hold up your phone. It buzzes with the flood alert sent when the analysis finished | "The system also warns people automatically. This is a real push notification, sent the moment a serious flood is detected." |
| 2:50 | Press **Download PDF report** | "One click makes a shareable report." |
| 3:00 | Show the model results (your evaluate figures) | "Compared with a classic threshold method, our U-Net scores IoU __ and F1 __." |

If the screen says **Demo data (synthetic)**, say so: "This run uses a simulated scene to demonstrate the software. Real runs use Sentinel-1 data from Google Earth Engine."

## Questions you may be asked
- **Why radar and not normal photos?** Radar works through cloud and at night. Floods happen under heavy cloud.
- **Why a U-Net?** It labels every pixel as water or not, and it works well with small datasets. We kept it small (about 1.9 million parameters) so it trains on a laptop.
- **How do you know it is accurate?** We test on separate flood events, including a region the model never trained on (Bolivia). We also compare it with a simple threshold method.
- **What are the limits?** Dense vegetation, cities and steep terrain can hide or mimic water. The satellite passes every 6 to 12 days. Exposure numbers use coarse population maps, so treat them as estimates.
- **Is it real time?** The pipeline runs live and streams progress. The data itself is as fresh as the latest satellite pass.
- **What is real and what is simulated?** Demo mode is synthetic and always labeled. Real mode uses Sentinel-1 from Earth Engine.

## If something goes wrong
- Blank map background: no internet. A grid shows instead. Everything else still works.
- Page will not open: check the `run.bat` window is still open, then go to http://127.0.0.1:8000/
- Phone does not buzz: check the laptop has internet, the topic matches in the ntfy app, and press **Send test alert** to see the exact error.
- Analysis fails in Real mode: switch to Demo and continue.
