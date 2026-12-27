using System.Numerics;
using GaussianSplat.Core;

static void Check(bool ok, string message) { if (!ok) throw new Exception(message); }
if (args.Length != 1) throw new ArgumentException("Pass the directory created by make demo");
foreach (var (name,count,duration) in new (string,int,float)[] {
    ("burst-study",3300,6), ("celestial-helix",7440,12),
    ("luminous-rosette",6316,12), ("prism-garden",9858,0) }) {
    string path = Path.Combine(args[0],name+".glb");
    var scene=GltfScene.Load(path,20000);
    Check(scene.Model.Splats.Length==count,"Gaussian count");
    Check(scene.Clips.Length==(duration>0?1:0),"clip count");
    if(duration>0) {
        Check(Math.Abs(scene.Clips[0].Duration-duration)<1e-5f,"duration");
        var player=scene.CreatePlayer();
        player.Evaluate(0,0,false); var start=player.Snapshot();
        player.Evaluate(0,duration*.217,false); var moving=player.Snapshot();
        Check(moving.Splats.Where((g,i)=>Vector3.Distance(g.Center,start.Splats[i].Center)>1e-4f).Any(),"motion");
        foreach(bool loop in new[]{false,true}) {
            player.Evaluate(0,duration,loop); var end=player.Snapshot();
            for(int i=0;i<count;i++) {
                var a=start.Splats[i]; var b=end.Splats[i];
                Check(Vector3.Distance(a.Center,b.Center)<2e-5f && Vector3.Distance(a.AxisX,b.AxisX)<2e-5f && Vector3.Distance(a.AxisY,b.AxisY)<2e-5f && Vector3.Distance(a.AxisZ,b.AxisZ)<2e-5f,"loop mismatch");
            }
        }
    }
    Console.WriteLine($"PASS {name}: {count} Gaussians, {duration} s");
}
