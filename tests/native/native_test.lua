local dir=__ROOT__
local function norm(path) return path:lower():gsub("\\","/") end
local function log(text)
  local file=assert(io.open(dir.."/test.log","a"));file:write(text.."\n");file:close()
end
local r=reaper
local project=dir.."/native-harness.rpp"
local function finish(message)
  log(message)
  if norm(r.GetResourcePath())==norm(dir) then
    r.OnStopButton()
    local _,project_path=r.EnumProjects(-1,"")
    assert(norm(project_path)==norm(project),"unexpected project path: "..tostring(project_path))
    r.Main_SaveProject(0,false)
    r.Main_OnCommand(40004,0)
  end
end
local function checked(fn)
  return function() local ok,err=xpcall(fn,debug.traceback);if not ok then finish("FAIL "..err) end end
end
local track,fx,phase,t0,stage,wait_until
local modes={0,2,2,1,3,0,1,2,3}
local function launch_phase()
  phase=phase+1
  r.gmem_write(0,phase)
  r.TrackFX_SetParam(track,fx,1,modes[phase])
  r.SetEditCurPos(1.75,false,false)
  if phase==1 then
    r.TrackFX_SetParam(track,fx,3,1.4)
    r.TrackFX_SetParam(track,fx,0,1)
  end
  r.OnPlayButton()
  stage="playing";t0=r.time_precise()
  log("phase "..phase.." started")
end
local function step()
  if stage=="waiting" then
    if r.time_precise()>wait_until then launch_phase() end
  elseif r.GetPlayPosition()>=3.30 then
    r.OnStopButton()
    local idx=phase*16
    local n=r.gmem_read(idx+1)
    local err=r.gmem_read(idx+2)
    local expect=r.gmem_read(idx+3)
    local actual=r.gmem_read(idx+4)
    log(string.format("phase %d frames %d error %.10g expected %.10g output %.10g",phase,n,err,expect,actual))
    assert(n>3000,"too few measured frames")
    assert(err/n<0.00000002,"audio did not match the phase oracle")
    if phase==#modes then finish("PASS all stereo host phases");return end
    stage="waiting";wait_until=r.time_precise()+.18
  elseif r.time_precise()-t0>8 then
    error("transport stalled: state "..r.GetPlayState().." position "..r.GetPlayPosition())
  end
  r.defer(checked(step))
end
local function setup()
  log("HOST "..r.GetAppVersion().." RESOURCE "..r.GetResourcePath())
  assert(norm(r.GetResourcePath())==norm(dir),"unexpected resource path")
  assert(r.CountTracks(0)==0,"expected blank project")
  r.gmem_attach("AfterimageNativeTest")
  r.GetSetProjectInfo(0,"PROJECT_SRATE",48000,true)
  r.GetSetProjectInfo(0,"PROJECT_SRATE_USE",1,true)
  r.InsertTrackAtIndex(0,false);track=r.GetTrack(0,0)
  r.SetMediaTrackInfo_Value(track,"I_PERFFLAGS",3)
  r.SetMediaTrackInfo_Value(r.GetMasterTrack(0),"D_VOL",0)
  local item=r.AddMediaItemToTrack(track)
  r.SetMediaItemInfo_Value(item,"D_LENGTH",8)
  local function effect(file,label)
    local id=r.TrackFX_AddByName(track,"JS: "..label,false,-1)
    if id<0 then id=r.TrackFX_AddByName(track,"JS: "..file,false,-1) end
    log("loaded "..file.." "..id)
    assert(id>=0,"missing "..file)
    return id
  end
  effect("TestSource","Afterimage test source")
  fx=effect("Afterimage","Afterimage - phrase change monitor")
  effect("TestMeter","Afterimage test meter")
  log("plugin parameters "..r.TrackFX_GetNumParams(track,fx))
  assert(r.TrackFX_GetNumParams(track,fx)>=4)
  phase=0;stage="waiting";wait_until=r.time_precise()+.20
  r.defer(checked(step))
end
checked(setup)()
