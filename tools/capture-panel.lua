local r=reaper
local dir = "__ROOT__"
local target="__TARGET__"
local function norm(x) return x:lower():gsub("\\","/") end
local function write(name,value)
  local f=assert(io.open(dir.."/"..name,"w")); f:write(value); f:close()
end
local function exists(name)
  local f=io.open(dir.."/"..name,"r"); if f then f:close();return true end
end
local function close_session()
  if norm(r.GetResourcePath())~=norm(dir) then return end
  r.OnStopButton()
  local _,path=r.EnumProjects(-1,"")
  if norm(path)==norm(dir.."/panel.rpp") then r.Main_SaveProject(0,false) end
  r.Main_OnCommand(40004,0)
end
local track,fx,stage,started,ready_time
local function defer(fn)
  r.defer(function()
    local ok,msg=xpcall(fn,debug.traceback)
    if not ok then write("error",msg);close_session() end
  end)
end
local function tick()
  local pos=r.GetPlayPosition()
  if stage==1 and pos>=1.6 then
    r.OnStopButton();r.gmem_write(0,2);r.SetEditCurPos(0,false,false)
    if target=="Afterimage" then r.TrackFX_SetParam(track,fx,1,3) end
    r.OnPlayButton();stage=2
  elseif stage==2 and pos>=1.4 then
    r.TrackFX_Show(track,fx,3)
    local hwnd=r.TrackFX_GetFloatingWindow(track,fx)
    if hwnd then
      write("panel-hwnd",tostring(hwnd));ready_time=r.time_precise();stage=3
    end
  elseif stage==3 and (exists("captured") or r.time_precise()-ready_time>15) then
    r.TrackFX_Show(track,fx,2);close_session();return
  end
  if r.time_precise()-started>28 then write("error","Timed out capturing effect panel");close_session();return end
  defer(tick)
end
local function setup()
  assert(norm(r.GetResourcePath())==norm(dir) and r.CountTracks(0)==0,"expected isolated empty project")
  r.GetSetProjectInfo(0,"PROJECT_SRATE",48000,true);r.GetSetProjectInfo(0,"PROJECT_SRATE_USE",1,true)
  r.InsertTrackAtIndex(0,false);track=r.GetTrack(0,0)
  r.SetMediaTrackInfo_Value(track,"I_NCHAN",4);r.SetMediaTrackInfo_Value(track,"I_PERFFLAGS",3)
  r.SetMediaTrackInfo_Value(r.GetMasterTrack(0),"D_VOL",0)
  r.SetMediaItemInfo_Value(r.AddMediaItemToTrack(track),"D_LENGTH",40)
  local source=r.TrackFX_AddByName(track,"JS: Lab panel source",false,-1);assert(source>=0,"fixture missing")
  r.TrackFX_SetParam(track,source,0,target=="Afterimage" and 0 or target=="Handoff" and 1 or 2)
  fx=r.TrackFX_AddByName(track,"JS: "..target,false,-1);assert(fx>=0,"effect missing")
  r.gmem_attach("LabPanelScope");r.gmem_write(0,1)
  if target=="Afterimage" then r.TrackFX_SetParam(track,fx,0,1) end
  r.SetEditCurPos(0,false,false);r.OnPlayButton()
  stage=1;started=r.time_precise();defer(tick)
end
defer(setup)
