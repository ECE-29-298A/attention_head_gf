# W2: how much dummy metal could the PDK fill rules put inside this tile?
# usage: klayout -b -r density_potential.rb -rd input=<gds> [-rd out=<txt>]
# For Metal1..Metal5 (GDS 34/36/42/46/81, datatype 0): drawn coverage of the whole tile (PR boundary = layout bbox,
# as density.rb's `extent`), and the area the TT PDK fill script (e8daeda libs.tech/klayout/tech/scripts/fill_metal.rb)
# may fill: tile minus same-layer metal sized by 2.0 um ("ignore_active" mode), and additionally minus the layers
# below/above sized by 2.0 um (DM.4..DM.7, its default mode). Its fill pattern is 2x2 um squares on a 3.2 um pitch,
# i.e. at most 4/10.24 = 39.1 % of a fillable region, so the best coverage after fill is bounded by
# drawn + 0.391 * fillable. No scribe-line ring is applied (a tile has none inside the chip).
ly = RBA::Layout::new
ly.read($input)
top = ly.top_cell
dbu = ly.dbu
box = top.bbox
tile = RBA::Region::new(box)
ta = tile.area * dbu * dbu
layers = { "Metal1" => [34, 0], "Metal2" => [36, 0], "Metal3" => [42, 0], "Metal4" => [46, 0], "Metal5" => [81, 0] }
reg = {}
layers.each do |n, (l, d)|
  li = ly.find_layer(l, d)
  reg[n] = li.nil? ? RBA::Region::new : RBA::Region::new(top.begin_shapes_rec(li)).merged
end
names = layers.keys
k = (2.0 / dbu).round
out = []
out << format("tile %.3f x %.3f um = %.1f um2 (bbox of %s)", box.width * dbu, box.height * dbu, ta, top.name)
names.each_with_index do |n, i|
  m = reg[n]
  drawn = m.area * dbu * dbu
  free1 = tile - m.sized(k)
  f1 = free1.area * dbu * dbu
  strict = free1.dup
  strict -= reg[names[i - 1]].sized(k) if i > 0
  strict -= reg[names[i + 1]].sized(k) if i + 1 < names.size
  f2 = strict.area * dbu * dbu
  out << format("%-7s drawn %6.2f %%  fillable(same-layer 2um) %6.2f %%  fillable(DM.4-7) %6.2f %%  best after fill <= %6.2f %% / %6.2f %%",
                n, 100 * drawn / ta, 100 * f1 / ta, 100 * f2 / ta, 100 * (drawn + 0.391 * f1) / ta, 100 * (drawn + 0.391 * f2) / ta)
end
txt = out.join("\n")
puts txt
File.write($out, txt + "\n") if $out
