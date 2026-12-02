local dir=__ROOT__
local r=reaper
local project=dir.."/native-harness.rpp"
local function norm(x) return x:lower():gsub("\\","/") end
local function log(x) local f=assert(io.open(dir.."/test.log","a"));f:write(x.."\n");f:close() end
local function finish(x)
  log(x)
  if norm(r.GetResourcePath())==norm(dir) then
    r.OnStopButton()
    local _,project_path=r.EnumProjects(-1,"")
    assert(norm(project_path)==norm(project),"unexpected project path: "..tostring(project_path))
    r.Main_SaveProject(0,false)
    r.Main_OnCommand(40004,0)
  end
end
local function checked(fn)
  return function() local ok,msg=xpcall(fn,debug.traceback);if not ok then finish("FAIL "..msg) end end
end
local track,fx,pass,waiting,scheduled,started
local mode={0,0,2,3}
local function write_audio()
  local count=math.floor(r.gmem_read(1)+.5)
  assert(count==177600,"incomplete print "..count)
  local f=assert(io.open(dir.."/pass-"..pass..".pcm","wb"))
  local block={}
  for i=0,2*count-1 do
    block[#block+1]=string.pack("<f",r.gmem_read(64+i))
    if #block>=4096 then f:write(table.concat(block));block={} end
  end
  f:write(table.concat(block));f:close()
  log("printed "..pass.." "..count.." frames")
end
local function step()
  if waiting then
    if r.time_precise()>=scheduled then
      pass=pass+1;r.gmem_write(0,pass);r.gmem_write(1,0)
      r.TrackFX_SetParam(track,fx,1,mode[pass]);r.SetEditCurPos(1.75,false,false)
      if pass==1 then r.TrackFX_SetParam(track,fx,0,1) end
      r.OnPlayButton();waiting=false;started=r.time_precise()
    end
  elseif r.GetPlayPosition()>5.58 then
    r.OnStopButton();write_audio()
    if pass==4 then finish("PASS all musical host phases");return end
    scheduled=r.time_precise()+.18;waiting=true
  elseif r.time_precise()-started>12 then error("transport did not advance") end
  r.defer(checked(step))
end
local function setup()
  log("HOST "..r.GetAppVersion().." RESOURCE "..r.GetResourcePath())
  assert(norm(r.GetResourcePath())==norm(dir) and r.CountTracks(0)==0)
  r.GetSetProjectInfo(0,"PROJECT_SRATE",48000,true);r.GetSetProjectInfo(0,"PROJECT_SRATE_USE",1,true)
  r.InsertTrackAtIndex(0,false);track=r.GetTrack(0,0);r.SetMediaTrackInfo_Value(track,"I_PERFFLAGS",3)
  r.SetMediaTrackInfo_Value(r.GetMasterTrack(0),"D_VOL",0)
  r.SetMediaItemInfo_Value(r.AddMediaItemToTrack(track),"D_LENGTH",9)
  local function load(name) local i=r.TrackFX_AddByName(track,"JS: "..name,false,-1);assert(i>=0,name);return i end
  load("Afterimage demo source");fx=load("Afterimage - phrase change monitor");load("Afterimage demo print")
  r.gmem_attach("AfterimageMusicalPrint");pass=0;waiting=true;scheduled=r.time_precise()+.2
  r.defer(checked(step))
end
checked(setup)()
