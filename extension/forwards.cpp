#include "extension.h"
#include "forwards.h"

static SourceMod::IForward* s_ondoneuploadingforward = nullptr;
static bool s_uploadCompletionDelivered = false;

static void OnUploadGameFrame(bool)
{
	if (s_uploadCompletionDelivered || !g_accelerator.IsMapStarted() || !g_accelerator.IsDoneUploading()) {
		return;
	}

	s_uploadCompletionDelivered = true;
	s_ondoneuploadingforward->Execute();
}

void extforwards::Init()
{
	s_ondoneuploadingforward = forwards->CreateForward("Accelerator_OnDoneUploadingCrashes", SourceMod::ExecType::ET_Ignore, 0, nullptr);
	if (s_ondoneuploadingforward) {
		s_uploadCompletionDelivered = false;
		smutils->AddGameFrameHook(OnUploadGameFrame);
	}
}

void extforwards::Shutdown()
{
	if (s_ondoneuploadingforward) {
		smutils->RemoveGameFrameHook(OnUploadGameFrame);
		forwards->ReleaseForward(s_ondoneuploadingforward);
		s_ondoneuploadingforward = nullptr;
	}
}

