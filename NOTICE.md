# Credits and component boundaries

Live Dub is a hybrid human/avatar prototype by Ben Weekes (benweekes73) and Yi Zu. It uses Agora RTC for source and dubbed media, Palabra or Google Gemini for speech translation, and Trulience A2C for audio-driven mouth coefficients.

## Trulience A2C

Trulience A2C models and model weights are proprietary, are not included in this repository, and are not licensed under the project license. Use requires separate authorization from Trulience, including an appropriate commercial agreement for commercial deployment. The prototype runs an earlier A2C model supplied privately. Newer licensed models can be integrated for customer deployments; improvement in this particular pipeline needs validation.

The A2C inference front end and rendering code originate from the Trulience renderer and are published with the owner's permission. Publishing their interfaces does not disclose the trained model or training dataset.

## Reference rendering assets

The reference mesh and textures under `live_dub/assets/reference/` are credited to Trulience and included with permission for this demonstration. They are excluded from the MIT code license. Obtain authorization from Trulience for other uses or redistribution of these assets. No additional model or training-data license is granted.

## Other components

Agora SDKs, MediaPipe, Google libraries, Palabra services and other dependencies retain their own licenses/service terms. Installation downloads external SDK/task files into ignored directories; they are not relicensed by this project. Check applicable terms for your deployment.

The inline Hack Day 2026 event mark comes from https://hackday.agoralab.co/ and identifies participation in that event. It is not a claim of endorsement or a grant of trademark rights.

The recording in `submission/yi-demo.mp4` is supplied by teammate Yi Zu for the hackathon presentation. It is excluded from the code license; permission to view it as part of the presentation does not license reuse of the participant's likeness or voice.

Optional local speech duration fitting calls an operator-supplied Rubber Band Library through its C API. No Rubber Band library binary is included in this repository. That external dependency has its own licensing terms; consult the [upstream project](https://breakfastquay.com/rubberband/) before distributing a combined runtime.
